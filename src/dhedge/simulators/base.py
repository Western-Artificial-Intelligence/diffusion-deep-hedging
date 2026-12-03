"""The Simulator interface and the conventions every simulator shares (docs/apis.md).

Draft until the interfaces freeze on November 24. What this file commits to:

- ``simulate(n_paths, seed, n_steps=21)`` returns a ``Paths``.
- ``seed`` is an int or a ``numpy.random.Generator``, and is required: no simulator ever draws
  from the global random state, and leaving the seed out would make a run unreproducible.
- ``Paths.spot`` has shape (n_paths, n_steps + 1), one row per path, column 0 the start price.
- ``Paths.vol`` is optional, annualized, same shape as spot. Simulators with a volatility state
  (Heston, and GBM with its constant sigma) fill it; others leave it None.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

TRADING_DAYS_PER_YEAR = 252
DT = 1.0 / TRADING_DAYS_PER_YEAR
EPISODE_STEPS = 21
START_PRICE = 100.0

Seed = int | np.random.Generator


@dataclass(frozen=True)
class Paths:
    spot: np.ndarray
    vol: np.ndarray | None = None


def make_rng(seed: Seed) -> np.random.Generator:
    """A Generator from an int seed, or the Generator itself. Never the global state."""
    if isinstance(seed, np.random.Generator):
        return seed
    if isinstance(seed, bool) or not isinstance(seed, int | np.integer):
        raise TypeError(f"seed must be an int or a numpy Generator, got {type(seed).__name__}")
    return np.random.default_rng(seed)


class Simulator(ABC):
    @abstractmethod
    def simulate(self, n_paths: int, seed: Seed, n_steps: int = EPISODE_STEPS) -> Paths:
        """Draw n_paths independent paths of n_steps daily steps."""
