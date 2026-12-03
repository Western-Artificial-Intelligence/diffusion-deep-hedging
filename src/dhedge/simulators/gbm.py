"""Geometric Brownian motion, the control world.

    dS = mu S dt + sigma S dW

simulated exactly (no discretization error) in log space:

    log S_{t+1} = log S_t + (mu - sigma^2 / 2) dt + sigma sqrt(dt) Z_t,   Z_t ~ N(0, 1) i.i.d.

So daily log returns are normal with mean (mu - sigma^2/2) dt and standard deviation
sigma sqrt(dt). Paths are built in float64 and cast at the end (float32 by default, for training).
Fitting to data comes with the firewall guard in week 3.
"""

from dataclasses import dataclass

import numpy as np

from dhedge.simulators.base import DT, EPISODE_STEPS, START_PRICE, Paths, Seed, Simulator, make_rng


@dataclass(frozen=True)
class GBM(Simulator):
    sigma: float = 0.20  # annualized, decimal
    mu: float = 0.0  # annualized drift
    s0: float = START_PRICE
    dt: float = DT
    dtype: type = np.float32

    def __post_init__(self):
        if not self.sigma > 0:
            raise ValueError(f"sigma must be positive, got {self.sigma}")
        if not self.s0 > 0:
            raise ValueError(f"s0 must be positive, got {self.s0}")
        if not self.dt > 0:
            raise ValueError(f"dt must be positive, got {self.dt}")

    @property
    def log_return_mean(self) -> float:
        """Theoretical mean of one step's log return."""
        return (self.mu - 0.5 * self.sigma**2) * self.dt

    @property
    def log_return_std(self) -> float:
        """Theoretical standard deviation of one step's log return."""
        return self.sigma * np.sqrt(self.dt)

    def simulate(self, n_paths: int, seed: Seed, n_steps: int = EPISODE_STEPS) -> Paths:
        if n_paths < 1 or n_steps < 1:
            raise ValueError(f"need n_paths >= 1 and n_steps >= 1, got {n_paths}, {n_steps}")
        rng = make_rng(seed)
        z = rng.standard_normal((n_paths, n_steps))
        log_increments = self.log_return_mean + self.log_return_std * z
        log_paths = np.zeros((n_paths, n_steps + 1))
        np.cumsum(log_increments, axis=1, out=log_paths[:, 1:])
        spot = (self.s0 * np.exp(log_paths)).astype(self.dtype)
        spot[:, 0] = self.s0  # exact, whatever the dtype
        vol = np.full_like(spot, self.sigma)
        return Paths(spot=spot, vol=vol)
