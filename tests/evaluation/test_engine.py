"""Tests for the P&L engine. The rules are in docs/engine.md.

Conventions: prices have shape (N, T+1), holdings (N, T). P&L is the seller's:
    pnl = premium + gains - fees - payoff
Everything is per one unit of the underlying. All tests run in float64.
"""

import pytest
import torch

from dhedge.evaluation.engine import Contract, PnLResult, compute_pnl, trading_gains_and_fees

DTYPE = torch.float64


def _t(values):
    return torch.tensor(values, dtype=DTYPE)


# The three-step example from docs/engine.md, worked out by hand.
EX_PRICES = _t([[100.0, 102.0, 99.0, 103.0]])
EX_HOLDINGS = _t([[0.5, 0.6, 0.4]])
EX_CALL = Contract(kind="call", strike=100.0)
EX_PREMIUM = 2.30
EX_COST = 0.001


def _loop_pnl(prices, holdings, strike, premium, c, kind="call"):
    """Plain for-loop P&L for ONE path (1-D inputs), written independently of the engine."""
    T = len(holdings)
    gains = 0.0
    fees = 0.0
    prev = 0.0
    for t in range(T):
        gains += holdings[t] * (prices[t + 1] - prices[t])
        fees += c * abs(holdings[t] - prev) * prices[t]
        prev = holdings[t]
    fees += c * abs(0.0 - prev) * prices[T]  # unwind at S_T, charged once
    if kind == "call":
        payoff = max(prices[T] - strike, 0.0)
    else:
        payoff = max(strike - prices[T], 0.0)
    return premium + gains - fees - payoff


# --- 1. No hedge -------------------------------------------------------------------------------


def test_no_hedge_pnl_is_premium_minus_payoff():
    # Final prices 112, 100, 95, 108: two in the money, one at the strike, one out of the money.
    prices = _t(
        [
            [100.0, 105.0, 108.0, 112.0],
            [100.0, 99.0, 101.0, 100.0],
            [100.0, 97.0, 96.0, 95.0],
            [100.0, 103.0, 107.0, 108.0],
        ]
    )
    holdings = torch.zeros(4, 3, dtype=DTYPE)
    premium = 2.30
    res = compute_pnl(prices, holdings, EX_CALL, premium, cost_rate=0.001)

    expected = premium - torch.clamp(prices[:, -1] - 100.0, min=0.0)
    assert torch.equal(res.pnl, expected)  # exact, not approximate
    assert torch.equal(res.fees, torch.zeros(4, dtype=DTYPE))
    assert torch.equal(res.gains, torch.zeros(4, dtype=DTYPE))


def test_no_hedge_out_of_the_money_keeps_whole_premium():
    prices = _t([[100.0, 98.0, 97.0, 95.0]])
    res = compute_pnl(prices, torch.zeros(1, 3, dtype=DTYPE), EX_CALL, 2.30, cost_rate=0.001)
    assert res.pnl.item() == 2.30


# --- 2. The three-step example, to the cent -----------------------------------------------------


def test_three_step_example_matches_hand_calculation():
    res = compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, EX_PREMIUM, cost_rate=EX_COST)
    assert res.gains.item() == pytest.approx(0.80, abs=1e-12)
    assert res.fees.item() == pytest.approx(0.1212, abs=1e-12)
    assert res.payoff.item() == pytest.approx(3.00, abs=1e-12)
    assert res.pnl.item() == pytest.approx(-0.0212, abs=1e-12)


def test_three_step_example_is_correct_to_the_cent():
    res = compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, EX_PREMIUM, cost_rate=EX_COST)
    assert round(res.pnl.item(), 2) == -0.02


# --- 3. Structure of the result ------------------------------------------------------------------


def test_result_is_a_named_tuple_that_unpacks():
    res = compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, EX_PREMIUM, cost_rate=EX_COST)
    assert isinstance(res, PnLResult)
    pnl, gains, fees, payoff = res
    assert torch.equal(pnl, res.pnl)
    assert torch.equal(gains, res.gains)
    assert torch.equal(fees, res.fees)
    assert torch.equal(payoff, res.payoff)
    assert res.pnl.shape == (1,)


def test_identity_pnl_equals_premium_plus_gains_minus_fees_minus_payoff():
    gen = torch.Generator().manual_seed(0)
    prices = 100.0 * torch.exp(0.02 * torch.randn(50, 22, generator=gen, dtype=DTYPE).cumsum(1))
    holdings = torch.rand(50, 21, generator=gen, dtype=DTYPE)
    res = compute_pnl(prices, holdings, Contract("call", 100.0), 2.30, cost_rate=0.0005)
    torch.testing.assert_close(res.pnl, 2.30 + res.gains - res.fees - res.payoff)


# --- 4. Fees: first purchase and unwind are each charged once ------------------------------------


def test_constant_holding_pays_only_purchase_and_unwind_fees():
    prices = _t([[100.0, 102.0, 99.0, 103.0]])
    holdings = torch.ones(1, 3, dtype=DTYPE)
    gains, fees = trading_gains_and_fees(prices, holdings, cost_rate=0.001)
    # Buy 1 share at S_0 = 100, sell 1 share at S_3 = 103, nothing in between.
    assert fees.item() == pytest.approx(0.001 * 100.0 + 0.001 * 103.0, abs=1e-12)
    assert gains.item() == pytest.approx(103.0 - 100.0, abs=1e-12)


def test_zero_cost_rate_means_zero_fees():
    res = compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, EX_PREMIUM, cost_rate=0.0)
    assert res.fees.item() == 0.0


def test_doubling_the_cost_rate_doubles_fees():
    one = compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, EX_PREMIUM, cost_rate=0.0005)
    two = compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, EX_PREMIUM, cost_rate=0.001)
    torch.testing.assert_close(two.fees, 2.0 * one.fees, rtol=1e-12, atol=0.0)


# --- 5. Independent cross-check against a plain for-loop ----------------------------------------


@pytest.mark.parametrize("kind", ["call", "put"])
@pytest.mark.parametrize("steps", [3, 5, 21, 84])
def test_vectorized_engine_matches_for_loop(kind, steps):
    gen = torch.Generator().manual_seed(1)
    n = 20
    prices = 100.0 * torch.exp(0.01 * torch.randn(n, steps + 1, generator=gen, dtype=DTYPE))
    prices[:, 0] = 100.0
    holdings = torch.rand(n, steps, generator=gen, dtype=DTYPE)

    res = compute_pnl(prices, holdings, Contract(kind, 100.0), 2.30, cost_rate=0.001)
    for i in range(n):
        expected = _loop_pnl(
            prices[i].tolist(), holdings[i].tolist(), 100.0, 2.30, 0.001, kind=kind
        )
        assert res.pnl[i].item() == pytest.approx(expected, abs=1e-10)


# --- 6. Premium: a float or one value per path --------------------------------------------------


def test_scalar_and_per_path_premium_agree_when_equal():
    gen = torch.Generator().manual_seed(2)
    prices = 100.0 * torch.exp(0.01 * torch.randn(8, 22, generator=gen, dtype=DTYPE))
    holdings = torch.rand(8, 21, generator=gen, dtype=DTYPE)
    scalar = compute_pnl(prices, holdings, EX_CALL, 2.30, cost_rate=0.001)
    per_path = compute_pnl(prices, holdings, EX_CALL, torch.full((8,), 2.30, dtype=DTYPE), 0.001)
    torch.testing.assert_close(scalar.pnl, per_path.pnl)


def test_per_path_premium_shifts_each_path_separately():
    prices = _t([[100.0, 101.0, 102.0, 103.0]] * 2)
    holdings = torch.zeros(2, 3, dtype=DTYPE)
    res = compute_pnl(prices, holdings, EX_CALL, _t([2.0, 5.0]), cost_rate=0.0)
    assert res.pnl.tolist() == [2.0 - 3.0, 5.0 - 3.0]


# --- 7. Shapes and inputs are checked ------------------------------------------------------------


def test_holdings_must_have_one_column_fewer_than_prices():
    with pytest.raises(ValueError):
        compute_pnl(EX_PRICES, torch.zeros(1, 4, dtype=DTYPE), EX_CALL, 2.30, cost_rate=0.001)


def test_batch_sizes_must_match():
    with pytest.raises(ValueError):
        compute_pnl(EX_PRICES, torch.zeros(2, 3, dtype=DTYPE), EX_CALL, 2.30, cost_rate=0.001)


def test_negative_cost_rate_is_rejected():
    with pytest.raises(ValueError):
        compute_pnl(EX_PRICES, EX_HOLDINGS, EX_CALL, 2.30, cost_rate=-0.001)


def test_engine_accepts_any_number_of_steps():
    for steps in (1, 5, 21, 84, 336):
        prices = torch.full((4, steps + 1), 100.0, dtype=DTYPE)
        res = compute_pnl(prices, torch.zeros(4, steps, dtype=DTYPE), EX_CALL, 2.30, 0.001)
        assert res.pnl.shape == (4,)


# --- 8. Costs only ever hurt ---------------------------------------------------------------------


def test_higher_cost_rate_never_raises_average_pnl():
    gen = torch.Generator().manual_seed(3)
    prices = 100.0 * torch.exp(0.01 * torch.randn(200, 22, generator=gen, dtype=DTYPE).cumsum(1))
    holdings = torch.rand(200, 21, generator=gen, dtype=DTYPE)
    means = [
        compute_pnl(prices, holdings, EX_CALL, 2.30, cost_rate=c).pnl.mean().item()
        for c in (0.0, 0.0001, 0.0005, 0.001, 0.005)
    ]
    assert all(a > b for a, b in zip(means, means[1:], strict=False))


# --- 9. Gradients flow to the holdings -----------------------------------------------------------


def test_gradient_reaches_holdings_and_is_finite_and_nonzero():
    gen = torch.Generator().manual_seed(4)
    prices = 100.0 * torch.exp(0.01 * torch.randn(16, 22, generator=gen, dtype=DTYPE).cumsum(1))
    holdings = torch.rand(16, 21, generator=gen, dtype=DTYPE).requires_grad_(True)
    res = compute_pnl(prices, holdings, EX_CALL, 2.30, cost_rate=0.001)
    res.pnl.mean().backward()
    assert holdings.grad is not None
    assert holdings.grad.shape == holdings.shape
    assert torch.isfinite(holdings.grad).all()
    assert holdings.grad.abs().sum() > 0


def test_gradient_equals_price_change_when_cost_is_zero():
    gen = torch.Generator().manual_seed(5)
    prices = 100.0 * torch.exp(0.01 * torch.randn(6, 11, generator=gen, dtype=DTYPE).cumsum(1))
    holdings = torch.rand(6, 10, generator=gen, dtype=DTYPE).requires_grad_(True)
    compute_pnl(prices, holdings, EX_CALL, 2.30, cost_rate=0.0).pnl.sum().backward()
    torch.testing.assert_close(holdings.grad, prices[:, 1:] - prices[:, :-1])


# --- 10. Convergence: a zero-cost delta hedge gets better as rebalancing gets finer --------------


def _bs_call_delta(spot, strike, time_left, sigma):
    d1 = (torch.log(spot / strike) + 0.5 * sigma**2 * time_left) / (sigma * time_left.sqrt())
    return torch.special.ndtr(d1)


def _delta_hedge_error_std(steps, n_paths=20_000, sigma=0.2, maturity=1.0, seed=0):
    gen = torch.Generator().manual_seed(seed)
    dt = maturity / steps
    z = torch.randn(n_paths, steps, generator=gen, dtype=DTYPE)
    log_returns = -0.5 * sigma**2 * dt + sigma * dt**0.5 * z  # r = 0
    start = torch.full((n_paths, 1), 100.0, dtype=DTYPE)
    prices = torch.cat([start, 100.0 * torch.exp(log_returns.cumsum(1))], dim=1)
    time_left = maturity - dt * torch.arange(steps, dtype=DTYPE)
    holdings = _bs_call_delta(prices[:, :-1], 100.0, time_left, sigma)
    d1 = (0.5 * sigma**2 * maturity) / (sigma * maturity**0.5)
    premium = 100.0 * (
        torch.special.ndtr(torch.tensor(d1))
        - torch.special.ndtr(torch.tensor(d1 - sigma * maturity**0.5))
    )
    res = compute_pnl(prices, holdings, EX_CALL, premium.item(), cost_rate=0.0)
    return res.pnl.std().item()


def test_zero_cost_delta_hedge_error_shrinks_like_inverse_sqrt_of_steps():
    steps = [10, 20, 40, 80, 160]
    stds = [_delta_hedge_error_std(n) for n in steps]
    x = torch.log(torch.tensor(steps, dtype=DTYPE))
    y = torch.log(torch.tensor(stds, dtype=DTYPE))
    slope = ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()
    assert slope.item() == pytest.approx(-0.5, abs=0.1)
