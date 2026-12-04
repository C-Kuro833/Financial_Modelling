"""Global Golden Butterfly: notebook-aligned data and interactive backtest.

The reference acquisition and validation functions below follow the submitted
API-based notebook, including the three justETF total-return series. No
substitute providers, funds, FX or policy-rate series are permitted. All
scenarios use the same validated EUR return panel.
"""
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd

ACQUISITION_VERSIONS = {"pandas": "2.2.3", "numpy": "2.4.6", "yfinance": "0.2.66"}

# ---------------------------------------------------------------- settings
START_DATE = "2008-02-01"
END_DATE = "2026-11-30"
START = pd.Timestamp(START_DATE)
END = pd.Timestamp(END_DATE)
FORMATION = START - pd.Timedelta(days=1)
COST = 0.001
SLEEVES = (
    "MSCI World equities",
    "Small-cap equities",
    "Long-term euro bonds",
    "Short-term euro bonds",
    "Physical gold",
)
DEFAULT_SLEEVE_WEIGHTS = (0.20,) * 5
DEFAULT_SMALL_CAP_US = 0.50
DEFAULT_REBALANCE = "Annually"
REBALANCE_MONTHS = {
    "Monthly": tuple(range(1, 13)),
    "Quarterly": (3, 6, 9, 12),
    "Semi-annually": (6, 12),
    "Annually": (12,),
    "Never": (),
}
PERIODS_PER_YEAR = 12
DOWNLOAD_START = "2008-01-01"
DOWNLOAD_END = (END + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
MONTHS = pd.period_range(FORMATION, END, freq="M")
MONTH_ENDS = MONTHS.to_timestamp(how="end").normalize()

# Fixed reference labels of the SAME securities; no automatic listing fallback.
# Tuples: (reference ticker, price-series currency). Three EUR funds are
# retrieved by ISIN from justETF instead of by their reference Yahoo ticker.
ASSETS = {
    "IQQW.DE": {"name": "iShares MSCI World UCITS ETF (Dist)",
                "role": "Developed-market equity growth",
                "listings": [("IQQW.DE", "EUR")]},
    "VBR": {"name": "Vanguard Small-Cap Value ETF",
            "role": "US small-cap value exposure", "listings": [("VBR", "USD")]},
    "DLS": {"name": "WisdomTree International SmallCap Dividend Fund",
            "role": "Developed ex-US/Canada dividend-paying small caps",
            "listings": [("DLS", "USD")]},
    "IBCL.DE": {"name": "iShares Euro Government Bond 15–30yr UCITS ETF",
                "role": "Long duration; potential protection when yields fall",
                "listings": [("IBGL.MI", "EUR")]},
    "IBCA.DE": {"name": "iShares Euro Government Bond 1–3yr UCITS ETF",
                "role": "Short duration; comparatively stable bond sleeve",
                "listings": [("IBGS.MI", "EUR")]},
    "VZLD.DE": {"name": "WisdomTree Physical Gold ETC",
                "role": "Physical gold; diversification, no income",
                "listings": [("PHAU.L", "USD")]},
}
# Additional US instruments used ONLY in the US Golden Butterfly comparator.
# VBR is already present in the main strategy, so only four new tickers are needed.
ASSETS.update({
    "VTI": {"name": "Vanguard Total Stock Market ETF",
            "role": "Broad US equity exposure", "listings": [("VTI", "USD")]},
    "TLT": {"name": "iShares 20+ Year Treasury Bond ETF",
            "role": "Long-duration US Treasuries", "listings": [("TLT", "USD")]},
    "SHY": {"name": "iShares 1–3 Year Treasury Bond ETF",
            "role": "Short-duration US Treasuries", "listings": [("SHY", "USD")]},
    "GLD": {"name": "SPDR Gold Shares",
            "role": "Physical gold (US-listed trust)", "listings": [("GLD", "USD")]},
})

REFERENCE_LISTINGS = {asset: details["listings"][0] for asset, details in ASSETS.items()}
assert all(len(details["listings"]) == 1 for details in ASSETS.values())

# Corrected notebook: use the same funds by ISIN, with reinvested distributions.
JUSTETF_ISINS = {
    "IQQW.DE": "IE00B0M62Q58",
    "IBGL.MI": "IE00B1FZS913",
    "IBGS.MI": "IE00B14X4Q57",
}

STRATEGY = "Global Golden Butterfly"
BENCHMARK = "Global 60/40"
# Main strategy and four comparators; unlisted holdings receive zero weight.
PORTFOLIO_WEIGHTS = {
    STRATEGY: {"IQQW.DE": 0.20, "VBR": 0.10, "DLS": 0.10,
               "IBCL.DE": 0.20, "IBCA.DE": 0.20, "VZLD.DE": 0.20},
    BENCHMARK: {"IQQW.DE": 0.60, "IBCL.DE": 0.20, "IBCA.DE": 0.20},
    "Global 40/60": {"IQQW.DE": 0.20, "VBR": 0.10, "DLS": 0.10,
                     "IBCL.DE": 0.30, "IBCA.DE": 0.30},
    "MSCI World": {"IQQW.DE": 1.00},
    "US Golden Butterfly": {"VTI": 0.20, "VBR": 0.20, "TLT": 0.20,
                            "SHY": 0.20, "GLD": 0.20},
}
TICKERS = list(ASSETS)
PORTFOLIOS = list(PORTFOLIO_WEIGHTS)
WEIGHTS = pd.DataFrame(PORTFOLIO_WEIGHTS).reindex(TICKERS).fillna(0.0)
NAMES = {ticker: details["name"] for ticker, details in ASSETS.items()}
assert START.is_month_start and END.is_month_end
assert WEIGHTS.shape == (10, 5)
assert np.allclose(WEIGHTS.sum(), 1) and (WEIGHTS >= 0).all().all()

# ---------------------------------------------------------------- data
PRICE_SOURCE = "justETF total-return series and Yahoo Finance / yfinance 0.2.66"
FX_TICKER = "EURUSD=X"
FX_SOURCE = "Yahoo Finance EURUSD=X / yfinance 0.2.66"
RF_KEY = "ECBDFR"
RF_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=ECBDFR"
RF_SOURCE = "FRED ECBDFR (ECB deposit facility rate)"


def load_market_data():
    """Use the acquisition and monthly-return rules of the assignment notebook."""
    import yfinance as yf
    import justetf_scraping

    if yf.__version__ != ACQUISITION_VERSIONS["yfinance"]:
        raise RuntimeError("The reference data loader requires yfinance 0.2.66.")

    # Corrected notebook: seven Yahoo listings and EUR/USD in one download.
    tickers = [ticker for ticker, _ in REFERENCE_LISTINGS.values()
               if ticker not in JUSTETF_ISINS] + [FX_TICKER]
    options = dict(start=DOWNLOAD_START, end=DOWNLOAD_END, interval="1d",
                   auto_adjust=True, progress=False, threads=False)
    data = yf.download(tickers, **options)
    if "Close" not in data:
        raise ValueError("Yahoo Finance returned no closing-price data.")
    daily = data["Close"].copy().reindex(columns=tickers)

    # As in the notebook, retry entirely missing tickers once at the same provider.
    missing = [ticker for ticker in tickers if daily[ticker].isna().all()]
    if missing:
        print(f"No data returned for {missing}; downloading them again.", flush=True)
        retry = yf.download(missing, **options)
        if "Close" not in retry:
            raise ValueError(f"Yahoo Finance returned no closing prices for {missing}.")
        again = retry["Close"].copy().reindex(columns=missing)
        daily = daily.combine_first(again)

    still_missing = [ticker for ticker in tickers if daily[ticker].isna().all()]
    if still_missing:
        raise ValueError(f"Missing Yahoo Finance series after retry: {still_missing}")
    if not daily.index.is_unique or not daily.index.is_monotonic_increasing:
        raise ValueError("Daily Yahoo Finance dates must be unique and increasing.")

    # Match the notebook: convert at daily frequency before selecting month-ends.
    # Forward-fill the FX rate only; do not forward-fill asset prices.
    # The notebook does not impose a separate age limit on the carried FX quote.
    usd_per_eur = daily[FX_TICKER].ffill()
    if (usd_per_eur.dropna() <= 0).any() or not np.isfinite(usd_per_eur.dropna()).all():
        raise ValueError("Invalid EUR/USD exchange rate.")
    for ticker, currency in REFERENCE_LISTINGS.values():
        if currency == "USD":
            daily[ticker] = daily[ticker] / usd_per_eur

    # Same EUR total-return input as the corrected notebook. The three series
    # already include reinvested distributions; no extra dividend or FX adjustment.
    start_date = pd.Timestamp(FORMATION).replace(day=1)
    expected_months = pd.date_range(FORMATION, END, freq="ME")
    for ticker, isin in JUSTETF_ISINS.items():
        df = justetf_scraping.load_chart(isin, currency="EUR")
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df.sort_index()
        if not df.index.is_unique:
            raise ValueError(f"Duplicate justETF dates: {ticker}")

        series = pd.to_numeric(df["quote_with_reinvested_dividends"], errors="coerce").dropna()
        series = series.loc[start_date:END]
        if not np.isfinite(series.to_numpy()).all() or not (series > 0).all():
            raise ValueError(f"Invalid justETF prices: {ticker}")
        monthly_justetf = series.resample("ME").last().reindex(expected_months)
        if not monthly_justetf.notna().all():
            raise ValueError(f"Missing justETF monthly prices: {ticker}")

        # Same historical distribution coverage check as the corrected notebook.
        dividends = pd.to_numeric(df["dividends"], errors="coerce").loc["2008":"2013"]
        annual_distributions = dividends.groupby(dividends.index.year).sum().reindex(range(2008, 2014))
        if not annual_distributions.notna().all() or not (annual_distributions > 0).all():
            raise ValueError(f"Missing historical justETF distributions: {ticker}")
        print(f"{ticker} ({isin}): {len(monthly_justetf)} monthly observations from justETF", flush=True)
        print("Recorded distributions, 2008-2013 (EUR per share):", flush=True)
        print(annual_distributions.round(4).to_string(), flush=True)
        daily = daily.join(series.rename(ticker), how="outer").sort_index()

    monthly = daily.resample("ME").last().loc[FORMATION:END]
    prices_eur = monthly[[ticker for ticker, _ in REFERENCE_LISTINGS.values()]].copy()
    prices_eur.columns = pd.Index(TICKERS, name="Product")
    asset_returns = (prices_eur / prices_eur.shift(1) - 1).iloc[1:]

    # Notebook Section 2: ECB deposit facility rate via FRED, not the ECB API.
    # Use the last available rate in the previous calendar month, without a
    # separate age limit. Annual percentage rates become monthly decimal rates.
    ecb_rate = pd.read_csv(RF_URL, index_col=0, parse_dates=True)[RF_KEY]
    risk_free = (ecb_rate.resample("ME").last().shift(1) / 100 / 12).loc[asset_returns.index]

    # Validate the same complete month-end panel and 7-day price freshness rule.
    # Additional sanity checks reject invalid inputs rather than changing them.
    if not prices_eur.index.equals(MONTH_ENDS) or prices_eur.shape != (227, 10):
        raise ValueError("Expected 227 month-end prices for each of the ten products.")
    if not np.isfinite(prices_eur.to_numpy()).all() or (prices_eur <= 0).any().any():
        raise ValueError("Missing or invalid month-end prices; retry the data download.")
    if not asset_returns.index.equals(MONTH_ENDS[1:]) or not risk_free.index.equals(asset_returns.index):
        raise ValueError("Expected 226 aligned monthly returns and risk-free rates.")
    if not np.isfinite(risk_free.to_numpy()).all():
        raise ValueError("Missing or invalid FRED risk-free rates.")
    if not np.isfinite(asset_returns.to_numpy()).all() or (asset_returns <= -1).any().any():
        raise ValueError("Invalid monthly asset returns.")

    audit_rows = []
    for product, (ticker, currency) in REFERENCE_LISTINGS.items():
        trade_dates = daily[ticker].dropna().index.to_series()
        last_close = trade_dates.resample("ME").last().loc[FORMATION:END]
        days_before = (last_close.index.to_series() - last_close).dt.days
        if (not last_close.index.equals(MONTH_ENDS) or last_close.isna().any()
                or (days_before > 7).any() or (days_before < 0).any()):
            raise ValueError(f"Missing or stale month-end price for {ticker}.")
        audit_rows.append({"Asset": product, "Product": ASSETS[product]["name"],
                           "Role": ASSETS[product]["role"], "Reference ticker": ticker,
                           "Price source": (f"justETF / {JUSTETF_ISINS[ticker]} (reinvested distributions)"
                                            if ticker in JUSTETF_ISINS else f"Yahoo Finance / yfinance {yf.__version__}"),
                           "Series currency": currency,
                           "FX source": (f"Yahoo Finance EURUSD=X / yfinance {yf.__version__}"
                                         if currency == "USD" else "Not required (series in EUR)"),
                           "First observation": last_close.iloc[0].date(),
                           "Last observation": last_close.iloc[-1].date(),
                           "Month-end observations": len(last_close)})

    return SimpleNamespace(
        prices=prices_eur, returns=asset_returns, risk_free=risk_free,
        audit=pd.DataFrame(audit_rows).set_index("Asset"), risk_free_source=RF_SOURCE,
        retrieved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


# ---------------------------------------------------------------- allocation and backtest
def redistribute_percentages(current, changed_index, new_value):
    """Keep the edited sleeve at its exact integer percentage and rebalance
    the other slider targets proportionally, using largest-remainder rounding.

    ``current`` may contain fractional percentages so callers can retain
    unrounded proportions between UI updates. When the remaining sleeves all
    have zero weight, distribute the available budget equally.
    """
    current = np.asarray(current, dtype=float)
    if (current.shape != (5,) or not np.isfinite(current).all()
            or (current < 0).any() or (current > 100).any()):
        raise ValueError("Five nonnegative percentage weights are required")
    if (changed_index not in range(5) or not np.isfinite(new_value)
            or not 0 <= new_value <= 100 or int(new_value) != new_value):
        raise ValueError("Invalid sleeve or requested weight")
    edited = int(new_value)
    other = [i for i in range(5) if i != changed_index]
    remaining = 100 - edited
    previous = current[other]
    raw = (remaining * previous / previous.sum() if previous.sum() > 0
           else np.full(len(other), remaining / len(other)))
    rounded = np.floor(raw).astype(int)
    # Stable ties preserve the displayed sleeve order.
    order = np.argsort(-(raw - rounded), kind="stable")
    rounded[order[:remaining - int(rounded.sum())]] += 1
    result = np.zeros(5, dtype=int)
    result[changed_index] = edited
    result[other] = rounded
    assert result.sum() == 100 and (result >= 0).all()
    return tuple(int(value) for value in result)


def build_weights(sleeve_weights=DEFAULT_SLEEVE_WEIGHTS,
                  small_cap_us=DEFAULT_SMALL_CAP_US):
    """Return all five portfolio target allocations as fractions.

    Sleeve order: MSCI World, small caps, long bonds, short bonds, gold.
    small_cap_us is the US fraction of the small-cap sleeve, not of total
    portfolio wealth. Only the strategy's weights change; benchmarks stay fixed.
    """
    sleeves = np.asarray(sleeve_weights, dtype=float)
    if (sleeves.shape != (5,) or not np.isfinite(sleeves).all()
            or (sleeves < 0).any() or (sleeves > 1).any()
            or not np.isclose(sleeves.sum(), 1, rtol=0, atol=1e-10)):
        raise ValueError("Five nonnegative sleeve weights must sum to 100%")
    if not np.isfinite(small_cap_us) or not 0 <= small_cap_us <= 1:
        raise ValueError("US share of the small-cap sleeve must be between 0% and 100%")
    world, small, long_bonds, short_bonds, gold = sleeves
    weights = WEIGHTS.copy(deep=True)
    weights.loc[:, STRATEGY] = 0.0
    weights.loc[["IQQW.DE", "VBR", "DLS", "IBCL.DE", "IBCA.DE", "VZLD.DE"], STRATEGY] = [
        world, small * small_cap_us, small * (1 - small_cap_us),
        long_bonds, short_bonds, gold,
    ]
    if (weights < 0).any().any() or not np.allclose(weights.sum(axis=0), 1):
        raise ValueError("Invalid target allocations")
    return weights


def rebalance(holdings, target, cost):
    """Solve self-financing transaction costs at a scheduled rebalance."""
    before = float(holdings.sum())
    after = before
    for _ in range(100):
        next_after = before - cost * np.abs(after * target - holdings).sum()
        if abs(next_after - after) <= 1e-13 * before:
            after = next_after
            break
        after = next_after
    else:
        raise RuntimeError("Rebalancing cost did not converge")
    new_holdings = after * target
    fee = cost * np.abs(new_holdings - holdings).sum()
    if not np.isclose(new_holdings.sum() + fee, before, rtol=1e-11, atol=1e-12):
        raise RuntimeError("Rebalancing cost did not conserve portfolio value")
    return new_holdings, fee


def backtest(asset_returns, weights, cost=COST, rebalance_frequency=DEFAULT_REBALANCE):
    """Monthly EUR backtest with scheduled rebalancing and proportional costs."""
    if rebalance_frequency not in REBALANCE_MONTHS:
        raise ValueError(f"Unknown rebalancing frequency: {rebalance_frequency}")
    rebalance_months = REBALANCE_MONTHS[rebalance_frequency]
    if asset_returns.empty:
        raise ValueError("No asset returns")
    if not 0 <= cost < 0.01:
        raise ValueError("cost must be between 0 and 1%")
    target = weights.reindex(asset_returns.columns).to_numpy(dtype=float)
    if not np.isfinite(target).all() or (target < 0).any() or not np.isclose(target.sum(), 1):
        raise ValueError("Portfolio target weights must be finite, nonnegative, and sum to one")
    if not asset_returns.index.is_unique or not asset_returns.index.is_monotonic_increasing:
        raise ValueError("Asset-return dates must be unique and increasing")
    if not np.isfinite(asset_returns).all().all() or (asset_returns <= -1).any().any():
        raise ValueError("Asset returns contain invalid values")

    holdings = target.copy()
    wealth = [1.0]
    returns, fees, weights_after = [], [], []
    for i, (date, monthly_returns) in enumerate(asset_returns.iterrows()):
        previous_value = holdings.sum()
        holdings = holdings * (1 + monthly_returns.to_numpy(dtype=float))
        fee = 0.0
        if date.month in rebalance_months and i < len(asset_returns) - 1:
            holdings, fee = rebalance(holdings, target, cost)
            if not np.allclose(holdings / holdings.sum(), target):
                raise RuntimeError("Rebalancing did not restore target weights")
        value = float(holdings.sum())
        if value <= 0 or fee < 0 or (holdings < 0).any():
            raise RuntimeError(f"Invalid portfolio value after returns for {date.date()}")
        returns.append(value / previous_value - 1)
        wealth.append(value)
        fees.append(fee)
        weights_after.append(holdings / value)

    portfolio_returns = pd.Series(returns, index=asset_returns.index, name=weights.name)
    formation_date = asset_returns.index[0] - pd.offsets.MonthEnd(1)
    wealth_index = pd.Series(
        wealth,
        index=pd.DatetimeIndex([formation_date]).append(portfolio_returns.index),
        name=weights.name,
    )
    if not np.allclose(wealth_index.pct_change(fill_method=None).iloc[1:], portfolio_returns):
        raise RuntimeError("Wealth path and monthly returns are inconsistent")
    if not np.allclose((1 + portfolio_returns).cumprod(), wealth_index.iloc[1:]):
        raise RuntimeError("Wealth compounding check failed")

    held_weights = pd.DataFrame(weights_after, index=asset_returns.index, columns=asset_returns.columns)
    return {
        "returns": portfolio_returns,
        "wealth": wealth_index,
        "fees": pd.Series(fees, index=portfolio_returns.index),
        "weights_after": held_weights,
    }


def performance_measures(returns, benchmark_returns, risk_free):
    """Notebook measures, calculated from aligned monthly net EUR returns."""
    if not returns.index.equals(benchmark_returns.index) or not returns.index.equals(risk_free.index):
        raise ValueError("Portfolio, benchmark, and risk-free series must have matching dates")
    if len(returns) < 2 or not np.isfinite(
        pd.concat([returns, benchmark_returns, risk_free], axis=1)
    ).all().all():
        raise ValueError("At least two complete monthly returns are required")

    k = PERIODS_PER_YEAR
    excess = returns - risk_free
    benchmark_excess = benchmark_returns - risk_free
    active = returns - benchmark_returns
    variance = benchmark_excess.var()
    beta = excess.cov(benchmark_excess) / variance if variance > 0 else np.nan
    alpha = k * (excess.mean() - beta * benchmark_excess.mean())

    def ratio(mean, deviation):
        return np.sqrt(k) * mean / deviation if deviation > 0 else np.nan

    wealth = (1 + returns).cumprod()
    high_water_mark = np.maximum(wealth.cummax(), 1)
    max_drawdown = (wealth / high_water_mark - 1).min()
    cagr = wealth.iloc[-1] ** (k / len(returns)) - 1
    worst_12m = ((1 + returns).rolling(12).apply(np.prod) - 1).min()
    downside_deviation = np.sqrt((np.minimum(excess, 0) ** 2).mean())
    return pd.Series({
        "Annualized average return": k * returns.mean(),
        "Annualized volatility": np.sqrt(k) * returns.std(),
        "Sharpe ratio": ratio(excess.mean(), excess.std()),
        "Alpha (annualized)": alpha,
        "Beta": beta,
        "Information ratio": ratio(active.mean(), active.std()),
        "Maximum drawdown": max_drawdown,
        "CAGR": cagr,
        "Worst 12-month return": worst_12m,
        "Sortino ratio": ratio(excess.mean(), downside_deviation),
    })


def run_backtests(asset_returns, risk_free, cost=COST, period=None,
                  sleeve_weights=DEFAULT_SLEEVE_WEIGHTS,
                  small_cap_us=DEFAULT_SMALL_CAP_US,
                  rebalance_frequency=DEFAULT_REBALANCE):
    """Run all five portfolios on one common window with identical trading rules.

    Only the main strategy's allocation changes with sleeve weights or regional split.
    Each selected window starts with fresh target holdings at wealth = 1.
    """
    weights = build_weights(sleeve_weights, small_cap_us)
    if period is None:
        selected_returns = asset_returns
        selected_rf = risk_free
    else:
        start, end = pd.Timestamp(period[0]), pd.Timestamp(period[1])
        selected_returns = asset_returns.loc[start:end]
        selected_rf = risk_free.reindex(selected_returns.index)
    if selected_returns.empty or selected_rf.isna().any():
        raise ValueError("The selected period has no complete aligned monthly observations")

    runs = {
        name: backtest(selected_returns, weights[name].rename(name), cost=cost,
                       rebalance_frequency=rebalance_frequency)
        for name in PORTFOLIOS
    }
    returns = pd.DataFrame({name: run["returns"] for name, run in runs.items()})
    wealth = pd.DataFrame({name: run["wealth"] for name, run in runs.items()})
    metrics = pd.DataFrame({
        name: performance_measures(returns[name], returns[BENCHMARK], selected_rf)
        for name in PORTFOLIOS
    })
    return SimpleNamespace(
        returns=returns,
        wealth=wealth,
        metrics=metrics,
        runs=runs,
        risk_free=selected_rf,
        weights=weights,
        settings={"cost": cost, "sleeve_weights": tuple(sleeve_weights),
                  "small_cap_us": small_cap_us,
                  "rebalance_frequency": rebalance_frequency,
                  "period": (selected_returns.index[0], selected_returns.index[-1])},
    )


# ---------------------------------------------------------------- deterministic checks
def check_calculations():
    dates = pd.period_range("2008-01", "2009-01", freq="M").to_timestamp(how="end").normalize()
    toy = pd.DataFrame(0.0, index=dates, columns=["A", "B"])
    toy.loc[dates[:2], "A"] = 1.0
    target = pd.Series([0.5, 0.5], index=toy.columns)
    free = backtest(toy, target, 0.0)
    paid = backtest(toy, target, COST)
    assert np.isclose(free["wealth"].iloc[1], 1.5)
    assert np.isclose(free["wealth"].iloc[2], 2.5)
    assert np.isclose(free["weights_after"].iloc[1, 0], 0.8)
    assert np.allclose(paid["weights_after"].loc[dates[-2]], [0.5, 0.5])
    assert np.count_nonzero(paid["fees"].to_numpy()) == 1
    assert np.isclose(paid["fees"].loc[dates[-2]], 1.5 * COST)
    assert np.isclose(paid["wealth"].iloc[-1], 2.5 - 1.5 * COST)
    flat = backtest(toy * 0, target, COST)
    assert np.allclose(flat["wealth"], 1) and np.allclose(flat["fees"], 0)

    benchmark = pd.Series(np.linspace(-0.02, 0.03, len(dates)), index=dates)
    risk_free = pd.Series(0.001, index=dates)
    portfolio = risk_free + 0.002 + 0.7 * (benchmark - risk_free)
    measures = performance_measures(portfolio, benchmark, risk_free)
    intercept, slope = np.linalg.lstsq(
        np.column_stack([np.ones(len(benchmark)), benchmark - risk_free]),
        portfolio - risk_free,
        rcond=None,
    )[0]
    assert np.isclose(measures["Alpha (annualized)"], intercept * 12)
    assert np.isclose(measures["Beta"], slope)
    identity = performance_measures(benchmark, benchmark, risk_free)
    assert np.isclose(identity["Beta"], 1)
    assert np.isclose(identity["Alpha (annualized)"], 0)
    assert np.isnan(identity["Information ratio"])

    # Additional notebook measures, including the risk-free downside target.
    extra = pd.Series([-0.20, 0.25] + [0.0] * 10 + [0.10], index=dates)
    zero_rf = pd.Series(0.0, index=dates)
    extra_m = performance_measures(extra, benchmark, zero_rf)
    assert np.isclose(extra_m["Maximum drawdown"], -0.20)
    assert np.isclose(extra_m["CAGR"], 1.10 ** (12 / 13) - 1)
    assert np.isclose(extra_m["Worst 12-month return"], 0.0)
    assert np.isclose(extra_m["Sortino ratio"],
                      np.sqrt(12) * (0.15 / 13) / (0.20 / np.sqrt(13)))
    short = pd.Series([0.00, 0.03], index=dates[:2])
    target_rf = pd.Series(0.01, index=dates[:2])
    short_m = performance_measures(short, benchmark.iloc[:2], target_rf)
    assert np.isclose(short_m["Sortino ratio"], np.sqrt(12) * 0.005 / np.sqrt(0.01**2 / 2))
    assert np.isnan(short_m["Worst 12-month return"])
    assert np.isnan(performance_measures(zero_rf, benchmark, zero_rf)["Sortino ratio"])
    assert len(extra_m) == 10

    assert list(WEIGHTS.columns) == PORTFOLIOS
    assert WEIGHTS.shape == (10, 5)
    assert np.allclose(WEIGHTS.sum(axis=0), 1)
    assert (WEIGHTS >= 0).all().all()
    assert np.allclose(
        WEIGHTS.loc[["IQQW.DE", "VBR", "DLS"], STRATEGY],
        WEIGHTS.loc[["IQQW.DE", "VBR", "DLS"], "Global 40/60"],
    )
    assert np.isclose(WEIGHTS.loc["IQQW.DE", "MSCI World"], 1)


    # Interactive assumptions: defaults reproduce the reference allocation.
    assert np.allclose(build_weights(), WEIGHTS)
    assert np.allclose(build_weights((.2, .2, .3, .3, 0))[STRATEGY], WEIGHTS["Global 40/60"])
    for i in range(5):
        for value in (0, 1, 20, 33, 99, 100):
            adjusted = redistribute_percentages((20,) * 5, i, value)
            assert sum(adjusted) == 100 and adjusted[i] == value
            scenario = build_weights(tuple(x / 100 for x in adjusted), .7)
            assert np.allclose(scenario.sum(), 1)
            assert np.allclose(scenario.drop(columns=STRATEGY), WEIGHTS.drop(columns=STRATEGY))
    assert redistribute_percentages((20,) * 5, 0, 40) == (40, 15, 15, 15, 15)
    assert redistribute_percentages((100, 0, 0, 0, 0), 0, 0) == (0, 25, 25, 25, 25)
    for split in (0, .5, 1):
        w = build_weights(small_cap_us=split)[STRATEGY]
        assert np.isclose(w["VBR"], .2 * split)
        assert np.isclose(w["DLS"], .2 * (1 - split))
    assert np.isclose(WEIGHTS.loc["GLD", "US Golden Butterfly"], 0.20)
    assert np.isclose(WEIGHTS.loc["VZLD.DE", "US Golden Butterfly"], 0.0)
    assert np.isclose(WEIGHTS.loc["VZLD.DE", STRATEGY], 0.20)
    assert np.isclose(WEIGHTS.loc["GLD", STRATEGY], 0.0)
    assert REFERENCE_LISTINGS == {
        "IQQW.DE": ("IQQW.DE", "EUR"), "VBR": ("VBR", "USD"),
        "DLS": ("DLS", "USD"), "IBCL.DE": ("IBGL.MI", "EUR"),
        "IBCA.DE": ("IBGS.MI", "EUR"), "VZLD.DE": ("PHAU.L", "USD"),
        "VTI": ("VTI", "USD"), "TLT": ("TLT", "USD"),
        "SHY": ("SHY", "USD"), "GLD": ("GLD", "USD"),
    }
    assert len(MONTH_ENDS) == 227
    monthly = backtest(toy, target, 0, "Monthly")
    quarterly = backtest(toy, target, 0, "Quarterly")
    assert np.isclose(monthly["wealth"].iloc[2], 2.25)
    assert np.isclose(quarterly["wealth"].iloc[2], 2.5)
    assert np.allclose(quarterly["weights_after"].loc[dates[2]], target)
    assert np.allclose(monthly["weights_after"].iloc[:-1], 0.5)
    semi = backtest(toy, target, COST, "Semi-annually")
    never = backtest(toy, target, COST, "Never")
    assert semi["fees"].loc[dates[5]] > 0
    assert np.allclose(semi["weights_after"].loc[dates[5]], target)
    assert np.allclose(never["fees"], 0)
    assert np.isclose(never["wealth"].iloc[-1], 2.5)
    assert np.allclose(never["weights_after"].iloc[-1], [.8, .2])


if __name__ == "__main__":
    check_calculations()
    print("Portfolio calculation checks passed.")
