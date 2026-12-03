"""GBM: shapes, start price, seeds, and log-return moments against theory."""

import numpy as np
import pytest

from dhedge.simulators.base import DT, EPISODE_STEPS, START_PRICE, Simulator
from dhedge.simulators.gbm import GBM

N_PATHS = 20_000
# Tolerance in standard errors. With ~420k draws a 4-SE miss happens about 1 time in 16,000.
N_SE = 4.0


def test_is_a_simulator():
    assert isinstance(GBM(), Simulator)


def test_shape_and_dtype():
    paths = GBM().simulate(100, seed=0)
    assert paths.spot.shape == (100, EPISODE_STEPS + 1)
    assert paths.spot.dtype == np.float32
    assert paths.vol.shape == paths.spot.shape


def test_float64_on_request():
    assert GBM(dtype=np.float64).simulate(10, seed=0).spot.dtype == np.float64


def test_first_column_is_start_price():
    paths = GBM().simulate(1000, seed=1)
    assert np.all(paths.spot[:, 0] == START_PRICE)
    assert np.all(GBM(s0=37.5).simulate(10, seed=1).spot[:, 0] == 37.5)


def test_prices_positive():
    assert np.all(GBM(sigma=0.8).simulate(1000, seed=2, n_steps=252).spot > 0)


def test_vol_is_constant_sigma():
    assert np.all(GBM(sigma=0.3).simulate(10, seed=0).vol == np.float32(0.3))


def test_same_seed_same_paths():
    a = GBM().simulate(500, seed=42).spot
    b = GBM().simulate(500, seed=42).spot
    np.testing.assert_array_equal(a, b)


def test_different_seeds_different_paths():
    a = GBM().simulate(500, seed=42).spot
    b = GBM().simulate(500, seed=43).spot
    assert not np.array_equal(a[:, 1:], b[:, 1:])


def test_generator_seed_matches_int_seed():
    a = GBM().simulate(50, seed=7).spot
    b = GBM().simulate(50, seed=np.random.default_rng(7)).spot
    np.testing.assert_array_equal(a, b)


def test_global_random_state_untouched():
    np.random.seed(123)
    before = np.random.get_state()[1].copy()
    GBM().simulate(100, seed=0)
    np.testing.assert_array_equal(np.random.get_state()[1], before)


@pytest.mark.parametrize("bad", [None, 1.5, "0", True])
def test_rejects_bad_seed(bad):
    with pytest.raises(TypeError):
        GBM().simulate(10, seed=bad)


@pytest.mark.parametrize("kwargs", [{"sigma": 0.0}, {"sigma": -0.2}, {"s0": 0.0}, {"dt": 0.0}])
def test_rejects_bad_parameters(kwargs):
    with pytest.raises(ValueError):
        GBM(**kwargs)


@pytest.mark.parametrize("sigma, mu", [(0.20, 0.0), (0.40, 0.10), (0.10, -0.05)])
def test_log_return_moments_match_theory(sigma, mu):
    gbm = GBM(sigma=sigma, mu=mu, dtype=np.float64)
    spot = gbm.simulate(N_PATHS, seed=2024).spot
    r = np.diff(np.log(spot), axis=1).ravel()
    n = r.size

    mean_theory = (mu - 0.5 * sigma**2) * DT
    std_theory = sigma * np.sqrt(DT)
    assert gbm.log_return_mean == pytest.approx(mean_theory)
    assert gbm.log_return_std == pytest.approx(std_theory)

    # Standard error of the sample mean is std/sqrt(n); of the sample std, about std/sqrt(2n).
    se_mean = std_theory / np.sqrt(n)
    se_std = std_theory / np.sqrt(2 * n)
    assert abs(r.mean() - mean_theory) < N_SE * se_mean
    assert abs(r.std(ddof=1) - std_theory) < N_SE * se_std


def test_terminal_mean_is_s0_exp_mu_t():
    # E[S_T] = s0 exp(mu T). Checks the -sigma^2/2 correction: without it the mean would be
    # off by a factor exp(sigma^2 T / 2).
    gbm = GBM(sigma=0.4, mu=0.1, dtype=np.float64)
    s_t = gbm.simulate(N_PATHS, seed=5, n_steps=252).spot[:, -1]
    t = 252 * DT
    expected = gbm.s0 * np.exp(gbm.mu * t)
    se = s_t.std(ddof=1) / np.sqrt(N_PATHS)
    assert abs(s_t.mean() - expected) < N_SE * se


def test_returns_independent_across_steps():
    spot = GBM(dtype=np.float64).simulate(N_PATHS, seed=9).spot
    r = np.diff(np.log(spot), axis=1)
    # Lag-1 correlation within each path, pooled; computed per path so no joins between paths.
    a, b = r[:, :-1].ravel(), r[:, 1:].ravel()
    rho = np.corrcoef(a, b)[0, 1]
    assert abs(rho) < N_SE / np.sqrt(a.size)
