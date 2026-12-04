"""Differentiable P&L engine. The accounting rules are in docs/engine.md.

Seller's P&L, everything per one unit of the underlying, r = 0:

    pnl = premium + gains - fees - payoff
    gains  = sum_{t=0}^{T-1} h_t (S_{t+1} - S_t)
    fees   = sum_{t=0}^{T}   c |h_t - h_{t-1}| S_t      (h_{-1} = 0, h_T = 0)
    payoff = max(S_T - K, 0) for a call, max(K - S_T, 0) for a put

Shapes: prices (N, T+1), holdings (N, T), every output (N,). T is inferred from the shapes.
Holding h_t is chosen at close S_t and held over [t, t+1). The engine never clips holdings and
never casts dtypes. Holdings are built by concatenation (no in-place writes) so gradients flow.
"""

from dataclasses import dataclass
from typing import NamedTuple

import torch


@dataclass(frozen=True)
class Contract:
    """A European option, always seen from the seller's side."""

    kind: str  # "call" or "put"
    strike: float

    def __post_init__(self):
        if self.kind not in ("call", "put"):
            raise ValueError(f"kind must be 'call' or 'put', got {self.kind!r}")

    def payoff(self, final_price: torch.Tensor) -> torch.Tensor:
        """Amount the seller owes at maturity, shape of final_price."""
        if self.kind == "call":
            return torch.clamp(final_price - self.strike, min=0.0)
        return torch.clamp(self.strike - final_price, min=0.0)


class PnLResult(NamedTuple):
    pnl: torch.Tensor
    gains: torch.Tensor
    fees: torch.Tensor
    payoff: torch.Tensor


def _check_inputs(prices: torch.Tensor, holdings: torch.Tensor, cost_rate: float) -> None:
    if prices.ndim != 2 or holdings.ndim != 2:
        raise ValueError(
            "prices and holdings must be 2-D, got "
            f"{tuple(prices.shape)} and {tuple(holdings.shape)}"
        )
    if prices.shape[0] != holdings.shape[0]:
        raise ValueError(
            f"batch size mismatch: prices {prices.shape[0]}, holdings {holdings.shape[0]}"
        )
    if holdings.shape[1] < 1 or prices.shape[1] != holdings.shape[1] + 1:
        raise ValueError(
            f"prices must have shape (N, T+1) and holdings (N, T), got "
            f"{tuple(prices.shape)} and {tuple(holdings.shape)}"
        )
    if cost_rate < 0:
        raise ValueError(f"cost_rate must be non-negative, got {cost_rate}")


def trading_gains_and_fees(
    prices: torch.Tensor, holdings: torch.Tensor, cost_rate: float
) -> tuple[torch.Tensor, torch.Tensor]:
    """Gains and proportional fees of one instrument. Returns (gains, fees), each (N,)."""
    _check_inputs(prices, holdings, cost_rate)

    # T price changes pair with T holdings.
    gains = (holdings * (prices[:, 1:] - prices[:, :-1])).sum(dim=1)

    # Pad with h_{-1} = 0 in front and h_T = 0 at the end: T+1 trades pair with T+1 prices.
    zeros = torch.zeros_like(holdings[:, :1])
    padded = torch.cat([zeros, holdings, zeros], dim=1)
    trades = (padded[:, 1:] - padded[:, :-1]).abs()
    fees = cost_rate * (trades * prices).sum(dim=1)
    return gains, fees


def compute_pnl(
    prices: torch.Tensor,
    holdings: torch.Tensor,
    contract: Contract,
    premium: float | torch.Tensor,
    cost_rate: float,
) -> PnLResult:
    """Seller's P&L per path. `premium` is a float or an (N,) tensor."""
    gains, fees = trading_gains_and_fees(prices, holdings, cost_rate)
    payoff = contract.payoff(prices[:, -1])
    pnl = premium + gains - fees - payoff
    return PnLResult(pnl=pnl, gains=gains, fees=fees, payoff=payoff)
