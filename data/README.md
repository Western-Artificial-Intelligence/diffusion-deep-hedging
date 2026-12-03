# data/

Local only. Git ignores everything in this folder except this README.

Option data may come with a licence that limits who can use it. Where it lives and who can access it is in `docs/data_decision.md`. Never commit it, and never put it in a public place.

## Rebuilding the data

```bash
pip install -e ".[data]"                     # yfinance, pyarrow, pandas-market-calendars
python -m dhedge.marketdata.fetch            # download everything and write the manifest
python -m dhedge.marketdata.fetch --check    # offline: checksums and trading calendar
python -m dhedge.marketdata.fetch --verify   # download again, compare with the manifest
pytest -m data                               # the same checks as tests
```

A full download takes about a minute. The script deletes nothing; it overwrites each file it writes.

## Layout

```
data/
  manifest.json                     one entry per file
  raw/<TICKER>.parquet              daily prices, one file per ticker (^GSPC is raw/GSPC.parquet)
  processed/pooled_returns.parquet  daily log returns for the generator pool
```

**Raw price files** have one row per trading day and the columns `date, open, high, low, close, dividends, splits`. `date` is a tz-naive calendar date. `close` is Yahoo's close: adjusted for splits, **not** for dividends. `dividends` is the cash amount on its ex-date, zero on other days.

**The manifest** records, for each file: `source`, `pulled` (the date it was downloaded), `rows`, `first_date`, `last_date`, `sha256` (the bytes on disk) and `content_sha256` (a hash of the table's values in a canonical text form, which doesn't depend on the parquet library). The top level records the date range and the yfinance version.

**Tickers** are listed in `src/dhedge/marketdata/universe.py`: the S&P 500 index (`^GSPC`), 28 large US stocks and 8 broad equity ETFs, SPY among them. They cover 2000-01-03 to 2026-11-30, except IWM (from 2000-05-26) and EFA (from 2001-08-27).

## How the download is pinned

Yahoo's adjusted close is recomputed every time a dividend is paid, so the same historical day gets a different value next month. Four choices make a rerun reproduce the same data:

1. **No adjusted prices are stored.** We store the unadjusted close plus the dividend column, and compute dividend-inclusive returns ourselves (`dhedge.marketdata.returns`). Those inputs don't change when new dividends arrive.
2. **The end date is fixed** (`END_DATE` in `universe.py`), so a rerun doesn't add rows. Extending the data is a reviewed change.
3. **Values are rounded** (prices to 4 decimals, dividends to 6) before hashing. That removes the float noise Yahoo adds between downloads.
4. **`--verify`** downloads everything again and compares content checksums. If a file changed, it prints the first date and column that differ.

The one change this can't prevent is a **new stock split**. Yahoo rescales a ticker's whole history after a split, so `--verify` will flag that ticker. Returns are unaffected, since a rescaled series has the same ratios. In that case we decide whether to re-pin.

Checked on 2026-12-03: two independent full rebuilds gave byte-identical files (equal `sha256` for all 38), and no ticker is missing or has extra days against the NYSE calendar.

## Design question: which price series should SPX hedging paths use?

*My reasoning; Ethan makes the final call.*

The candidates are the S&P 500 price index (`^GSPC`), a total-return version of it (SPY with dividends reinvested), and SPY's raw price.

**Recommendation: the price index, `^GSPC`, rescaled to 100 at the start of each episode.** An SPX option pays off on the price index, so the payoff is only right if the path is that index. A total-return path would overstate the final level by about `exp(q·τ)` and so overstate every call payoff. SPY's raw price is worse than either: it tracks SPX/10 less a 0.09 percent expense ratio, and it drops about 0.4 percent on each quarterly ex-dividend date, which would put fake jumps into the paths.

**The bias this introduces.** Someone who really hedges with the stocks (or SPY) collects dividends at a yield `q` on what they hold. The price index leaves that income out. With zero rates, the index is not a martingale: under the pricing measure it drifts down at rate `q`, and its forward is `S·exp(-q·τ)` rather than `S`. For a seller of a call, hedged by holding `Δ` units:

- **Size.** The missing carry is about `Δ · S · q · τ` per episode. SPY's dividend yield averaged 1.9 percent from 2000 to 2016 and 1.6 percent from 2017 to 2025. For an at-the-money one-month call (`Δ ≈ 0.5`, `S = 100`, `τ = 21/252`) that is `0.5 × 100 × 0.0175 × 0.083 ≈ 0.07`. That's about 3 percent of the 2.30 premium, or 7 basis points of notional per episode.
- **Sign.** The hedge holds the stock long, so leaving out dividends makes the seller's average P&L look slightly *worse* than a real hedge's. For a put, the hedge is short, so the sign flips.
- **What it touches.** It shifts the mean, not the spread. It is the same for every agent evaluated on the same real paths, so it doesn't change the ranking between agents. It does matter in two places: (a) comparing absolute P&L with a premium from a zero-dividend Black-Scholes formula, since the market premium is priced off the lower forward, so calls are slightly cheaper and puts dearer than our formula says; and (b) fitting simulators, where the series a simulator is fitted to sets its drift. If the classical simulators fit price-index returns but the generator trains on total returns (the pool below), their drifts differ by about `q`. Drift neutralization (PRD 6.1) removes that, which is one more reason to keep it.

A cleaner alternative, if we ever want zero bias, is to keep the price-index path for the payoff and add a dividend cash flow `h_t · S_t · q · Δt` to the hedge P&L each step. I'd not do that now: it needs a daily dividend yield series and changes the engine rules in `docs/engine.md`.

Zero rates have a related effect with the opposite sign: a real hedger pays interest to finance the stock, so the true carry is `(r - q)`. In 2023 and 2024, `r` was about 5 percent, which outweighs `q`.

## Pooled returns (hand-off to Dev 2)

`processed/pooled_returns.parquet`, loaded with:

```python
from dhedge.marketdata.returns import load_pooled_returns
df = load_pooled_returns()            # long: columns date, ticker, log_return
wide = load_pooled_returns(wide=True) # one column per ticker, NaN before a ticker starts
```

- **Rows:** one per (trading day, ticker). The 36 pool tickers are in `universe.POOL`. `^GSPC` is not in the pool.
- **Values:** daily log total returns, `log((close_t + dividend_t) / close_{t-1})`, as float64. They are raw, not volatility-standardized; that's the generator's job.
- **Dates:** a ticker's first date is the day after its first close. Every ticker has every NYSE trading day from its start to 2026-11-30, with no gaps.
- **The firewall:** the file goes up to 2026-11-30. Anything you fit must use only dates up to 2016-12-31. The guard function arrives in week 3; until then, filter with `df[df.date <= "2016-12-31"]`.
- **Known caveats:** every name is a survivor as of 2026, so the pool leans toward winners. Some names have real one-day crashes in the data (AAPL -52 percent on 2000-09-29, PG -30 percent on 2000-03-07); these are not errors.
