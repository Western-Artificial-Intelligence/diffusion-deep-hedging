"""Simulator interface and shared constants (see docs/apis.md, still a draft)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

TRADING_DAYS_PER_YEAR = 252
DT = 1 / TRADING_DAYS_PER_YEAR
EPISODE_STEPS = 21
START_PRICE = 100.0


@dataclass
class Paths:
    spot: np.ndarray  # (n_paths, n_steps + 1), column 0 is the start price
    vol: np.ndarray | None = None  # annualized vol, same shape, if the model has one


def make_rng(seed):
    # seed can be an int or a Generator. No default on purpose, so every run is reproducible.
    if seed is None:
        raise TypeError("pass a seed (int or np.random.Generator)")
    return np.random.default_rng(seed)


class Simulator(ABC):
    @abstractmethod
    def simulate(self, n_paths, seed, n_steps=EPISODE_STEPS) -> Paths: ...
