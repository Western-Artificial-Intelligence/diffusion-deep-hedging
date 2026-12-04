"""Geometric Brownian motion.

Simulated exactly in log space:
    log S_{t+1} = log S_t + (mu - sigma^2/2) dt + sigma sqrt(dt) Z
so daily log returns are normal with mean (mu - sigma^2/2) dt and std sigma sqrt(dt).
"""

import numpy as np

from dhedge.simulators.base import DT, EPISODE_STEPS, START_PRICE, Paths, Simulator, make_rng


class GBM(Simulator):
    def __init__(self, sigma=0.20, mu=0.0, s0=START_PRICE, dt=DT, dtype=np.float32):
        if sigma <= 0 or s0 <= 0 or dt <= 0:
            raise ValueError("sigma, s0 and dt must all be positive")
        self.sigma = sigma
        self.mu = mu
        self.s0 = s0
        self.dt = dt
        self.dtype = dtype

    @property
    def log_return_mean(self):
        return (self.mu - 0.5 * self.sigma**2) * self.dt

    @property
    def log_return_std(self):
        return self.sigma * np.sqrt(self.dt)

    def simulate(self, n_paths, seed, n_steps=EPISODE_STEPS):
        rng = make_rng(seed)
        z = rng.standard_normal((n_paths, n_steps))
        log_returns = self.log_return_mean + self.log_return_std * z

        # cumulative log return, with a column of zeros in front for the start
        log_paths = np.zeros((n_paths, n_steps + 1))
        log_paths[:, 1:] = np.cumsum(log_returns, axis=1)

        spot = (self.s0 * np.exp(log_paths)).astype(self.dtype)  # computed in float64, then cast
        vol = np.full_like(spot, self.sigma)  # constant for GBM
        return Paths(spot=spot, vol=vol)
