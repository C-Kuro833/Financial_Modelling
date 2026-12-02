"""Global Golden Butterfly: notebook-aligned data and interactive backtest.

The reference acquisition and validation functions below follow the submitted
API-based notebook. No substitute listings, FX providers or policy-rate series
are permitted. All scenarios use the same validated EUR return panel.
"""
import io
import time
import json
import hashlib
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd

ACQUISITION_VERSIONS = {"requests": "2.32.5", "yfinance": "0.2.66"}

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
DOWNLOAD_START = (FORMATION.to_period("M") - 1).start_time.strftime("%Y-%m-%d")
DOWNLOAD_END = (END + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
MONTHS = pd.period_range(FORMATION, END, freq="M")
MONTH_ENDS = MONTHS.to_timestamp(how="end").normalize()

# Fixed reference listings of the SAME securities; no automatic listing fallback.
# Tuples: (Yahoo Finance ticker, trading currency).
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
def clean_series(s, name):
    s = pd.to_numeric(s, errors="coerce").dropna().astype(float)
    s.index = pd.DatetimeIndex(s.index).tz_localize(None).normalize()
    s = s.sort_index()
    if s.empty or s.index.has_duplicates or not np.isfinite(s).all():
        raise ValueError(f"{name}: empty, duplicate or invalid observations")
    return s.rename(name)


def checked_prices(s, ticker):
    s = clean_series(s, ticker).loc[DOWNLOAD_START:END]
    if s.empty or (s <= 0).any():
        raise ValueError(f"{ticker}: empty or nonpositive price series")
    return s


def month_end_observations(s):
    rows = pd.DataFrame({"price": s, "observed_date": s.index})
    last = rows.groupby(rows.index.to_period("M")).last().reindex(MONTHS)
    last.index = MONTH_ENDS
    lag = (last.index.to_series() - last["observed_date"]).dt.days
    bad = last["price"].isna() | lag.isna() | (lag > 7) | (lag < 0)
    if bad.any():
        issues = []
        for date in last.index[bad][:8]:
            observed = last.at[date, "observed_date"]
            why = ("no observation" if pd.isna(observed) else
                   f"last close {observed.date()}, {int(lag.loc[date])} days from month-end")
            issues.append(f"{date:%Y-%m} ({why})")
        raise ValueError(f"missing/stale month-end closes ({int(bad.sum())} months): "
                         + "; ".join(issues)
                         + f". Available dates: {s.index.min().date()} to {s.index.max().date()}")
    if (last["price"] <= 0).any():
        raise ValueError("nonpositive month-end observation")
    return last


def asof_rate(s, dates, max_days=5):
    return s.reindex(pd.DatetimeIndex(dates), method="ffill",
                     tolerance=pd.Timedelta(days=max_days))



# Fixed notebook API readers. Retries stay with the original source.
PRICE_SOURCE = "Yahoo Finance / yfinance 0.2.66"
FX_TICKER = "EURUSD=X"
FX_SOURCE = "Yahoo Finance EURUSD=X / yfinance 0.2.66"
RF_KEY = "D.U2.EUR.4F.KR.DFR.LEV"
RF_SOURCE = "ECB FM." + RF_KEY


def retry_same_source(fetch, label, attempts=3):
    """Retry transient failures at the same provider; never change the dataset definition."""
    errors = []
    for attempt in range(attempts):
        try:
            return fetch()
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"{label}: fixed source unavailable. No data were substituted. " + " | ".join(errors))


def yahoo_daily(ticker, currency, is_fx=False):
    import yfinance as yf
    if yf.__version__ != ACQUISITION_VERSIONS["yfinance"]:
        raise RuntimeError("The API capture requires the pinned yfinance version.")

    def fetch():
        obj = yf.Ticker(ticker)
        history = obj.history(start=DOWNLOAD_START, end=DOWNLOAD_END, interval="1d",
                              auto_adjust=not is_fx, actions=False, timeout=30)
        if history.empty or "Close" not in history:
            raise ValueError("no closing prices returned")
        if obj.history_metadata.get("currency") != currency:
            raise ValueError(f"currency mismatch: expected {currency}, got {obj.history_metadata.get('currency')!r}")
        series = checked_prices(history["Close"], ticker)
        month_end_observations(series)
        return series

    return retry_same_source(fetch, ticker)


def ecb_daily():
    import requests
    url = f"https://data-api.ecb.europa.eu/service/data/FM/{RF_KEY}"

    def fetch():
        response = requests.get(url, params={"format": "csvdata", "startPeriod": DOWNLOAD_START,
                                              "endPeriod": END_DATE}, timeout=40,
                                headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"})
        response.raise_for_status()
        frame = pd.read_csv(io.StringIO(response.text))
        if not {"TIME_PERIOD", "OBS_VALUE"}.issubset(frame.columns):
            raise ValueError("Unexpected ECB API response")
        return clean_series(pd.Series(frame["OBS_VALUE"].to_numpy(),
                                      index=pd.to_datetime(frame["TIME_PERIOD"])), RF_KEY).loc[DOWNLOAD_START:END]

    return retry_same_source(fetch, RF_SOURCE)


def asof_observations(series, dates, max_days=7):
    """Values and their actual observation dates, never using a future observation."""
    dates = pd.DatetimeIndex(dates)
    pos = series.index.get_indexer(dates, method="pad", tolerance=pd.Timedelta(days=max_days))
    if (pos < 0).any():
        raise ValueError(f"{series.name}: missing contemporaneous observations")
    return series.iloc[pos].to_numpy(dtype=float), series.index[pos]


def date_text(value):
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def capture_market_snapshot():
    """API acquisition using exactly the notebook's fixed providers and listings."""
    fx = yahoo_daily(FX_TICKER, "USD", is_fx=True)
    assets = {}
    for asset, (ticker, currency) in REFERENCE_LISTINGS.items():
        print(f"Loading fixed reference listing {ticker} ({currency}) ...", flush=True)
        obs = month_end_observations(yahoo_daily(ticker, currency))
        if currency == "USD":
            fx_values, fx_dates = asof_observations(fx, obs["observed_date"])
        else:
            fx_values, fx_dates = np.ones(len(obs)), [None] * len(obs)
        observations = []
        for (month, row), fx_value, fx_date in zip(obs.iterrows(), fx_values, fx_dates):
            observations.append({"month_end": date_text(month), "price_date": date_text(row["observed_date"]),
                                 "adjusted_close": float(row["price"]), "fx_usd_per_eur": float(fx_value),
                                 "fx_date": None if fx_date is None else date_text(fx_date)})
        assets[asset] = {"ticker": ticker, "currency": currency, "price_source": PRICE_SOURCE,
                         "fx_source": FX_SOURCE if currency == "USD" else "Not required (EUR listing)",
                         "observations": observations}
        print(f"  OK: {len(observations)} complete month-end observations.", flush=True)
    print("Loading fixed ECB deposit facility rate ...", flush=True)
    policy = ecb_daily()
    rates, rate_dates = asof_observations(policy, MONTH_ENDS[:-1])
    rf_rows = [{"return_month_end": date_text(month), "as_of": date_text(prior),
                "rate_date": date_text(actual), "annual_rate_pct": float(rate)}
               for month, prior, actual, rate in zip(MONTH_ENDS[1:], MONTH_ENDS[:-1], rate_dates, rates)]
    return {"schema_version": 1, "formation": date_text(FORMATION), "start": START_DATE,
            "end": END_DATE, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "acquisition_versions": dict(ACQUISITION_VERSIONS), "assets": assets,
            "risk_free": {"source": RF_SOURCE, "observations": rf_rows}}


def snapshot_bytes(snapshot):
    # Python's JSON float round-trip retains the exact binary64 input observations.
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("utf-8")


def snapshot_digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate_snapshot(snapshot):
    """Validate complete, correctly dated and finite reference inputs before using them."""
    if (snapshot["schema_version"] != 1 or snapshot["formation"] != date_text(FORMATION)
            or snapshot["start"] != START_DATE or snapshot["end"] != END_DATE):
        raise ValueError("Snapshot schema or reference period mismatch")
    if set(snapshot["assets"]) != set(ASSETS):
        raise ValueError("Snapshot asset universe mismatch")
    if snapshot["acquisition_versions"] != ACQUISITION_VERSIONS:
        raise ValueError("Snapshot acquisition version mismatch")
    timestamp = datetime.fromisoformat(snapshot["retrieved_at_utc"])
    if timestamp.tzinfo is None or timestamp.date() < END.date():
        raise ValueError("Invalid retrieval timestamp")
    for asset, (ticker, currency) in REFERENCE_LISTINGS.items():
        entry = snapshot["assets"][asset]
        if (entry["ticker"] != ticker or entry["currency"] != currency or entry["price_source"] != PRICE_SOURCE
                or entry["fx_source"] != (FX_SOURCE if currency == "USD" else "Not required (EUR listing)")):
            raise ValueError(f"{asset}: reference source mismatch")
        frame = pd.DataFrame(entry["observations"])
        month_dates = pd.DatetimeIndex(pd.to_datetime(frame["month_end"]))
        observed = pd.DatetimeIndex(pd.to_datetime(frame["price_date"]))
        if not month_dates.equals(MONTH_ENDS) or observed.isna().any():
            raise ValueError(f"{asset}: missing or misaligned monthly observations")
        lag = (month_dates - observed).days
        if (lag < 0).any() or (lag > 7).any() or not (observed.to_period("M") == month_dates.to_period("M")).all():
            raise ValueError(f"{asset}: invalid month-end trading date")
        values = frame[["adjusted_close", "fx_usd_per_eur"]].to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values <= 0).any():
            raise ValueError(f"{asset}: nonpositive or invalid adjusted close/FX rate")
        if currency == "USD":
            fx_dates = pd.DatetimeIndex(pd.to_datetime(frame["fx_date"]))
            fx_lag = (observed - fx_dates).days
            if fx_dates.isna().any() or (fx_lag < 0).any() or (fx_lag > 7).any():
                raise ValueError(f"{asset}: invalid FX observation date")
        elif not (frame["fx_date"].isna().all() and (values[:, 1] == 1).all()):
            raise ValueError(f"{asset}: EUR prices must not be FX-converted")
    rf = pd.DataFrame(snapshot["risk_free"]["observations"])
    if snapshot["risk_free"]["source"] != RF_SOURCE:
        raise ValueError("Unexpected risk-free source")
    if not pd.DatetimeIndex(pd.to_datetime(rf["return_month_end"])).equals(MONTH_ENDS[1:]):
        raise ValueError("Incomplete risk-free monthly observations")
    prior = pd.DatetimeIndex(pd.to_datetime(rf["as_of"]))
    observed = pd.DatetimeIndex(pd.to_datetime(rf["rate_date"]))
    lag = (prior - observed).days
    if (not prior.equals(MONTH_ENDS[:-1]) or observed.isna().any()
            or (lag < 0).any() or (lag > 7).any()
            or not np.isfinite(rf["annual_rate_pct"].to_numpy(dtype=float)).all()):
        raise ValueError("Invalid or forward-looking risk-free observations")


def market_data_from_snapshot(snapshot):
    """Validate API observations and recompute the notebook's EUR return panel."""
    raw = snapshot_bytes(snapshot)
    validate_snapshot(snapshot)
    prices, audit = {}, []
    for asset in ASSETS:
        entry = snapshot["assets"][asset]
        rows = pd.DataFrame(entry["observations"])
        values = rows["adjusted_close"].to_numpy(dtype=float) / rows["fx_usd_per_eur"].to_numpy(dtype=float)
        prices[asset] = values
        audit.append({"Asset": asset, "Product": ASSETS[asset]["name"], "Role": ASSETS[asset]["role"],
                      "Yahoo ticker used": entry["ticker"], "Price source": entry["price_source"],
                      "Trading currency": entry["currency"], "FX source": entry["fx_source"],
                      "First close": rows["price_date"].iloc[0], "Last close": rows["price_date"].iloc[-1],
                      "Month-end observations": len(values)})
    prices = pd.DataFrame(prices, index=MONTH_ENDS)
    assert np.isfinite(prices).all().all() and (prices > 0).all().all()
    policy = pd.DataFrame(snapshot["risk_free"]["observations"])
    rf = pd.Series(policy["annual_rate_pct"].to_numpy(dtype=float) / 100 / PERIODS_PER_YEAR,
                   index=MONTH_ENDS[1:], name="EUR risk-free proxy")
    returns = prices.pct_change(fill_method=None).iloc[1:]
    assert returns.index.equals(rf.index) and np.isfinite(returns).all().all()
    assert (returns > -1).all().all()
    return SimpleNamespace(
        prices=prices, returns=returns, risk_free=rf,
        audit=pd.DataFrame(audit).set_index("Asset"), risk_free_source=RF_SOURCE,
        retrieved_at_utc=snapshot["retrieved_at_utc"], snapshot_sha256=snapshot_digest(raw),
    )


def load_market_data():
    """Fetch current API vintage of the fixed reference window (not a frozen file)."""
    return market_data_from_snapshot(capture_market_snapshot())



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
    variance = benchmark_excess.var(ddof=1)
    beta = excess.cov(benchmark_excess) / variance if variance > 1e-20 else np.nan
    alpha = k * (excess.mean() - beta * benchmark_excess.mean())

    def ratio(mean, deviation):
        return np.sqrt(k) * mean / deviation if deviation > 1e-12 else np.nan

    wealth = np.r_[1.0, (1 + returns).cumprod().to_numpy()]
    max_drawdown = np.min(wealth / np.maximum.accumulate(wealth) - 1)
    cagr = wealth[-1] ** (k / len(returns)) - 1
    worst_12m = ((1 + returns).rolling(12).apply(np.prod, raw=True) - 1).min()
    downside_deviation = np.sqrt(np.mean(np.minimum(excess.to_numpy(), 0.0) ** 2))
    return pd.Series({
        "Annualized average return": k * returns.mean(),
        "Annualized volatility": np.sqrt(k) * returns.std(ddof=1),
        "Sharpe ratio": ratio(excess.mean(), excess.std(ddof=1)),
        "Alpha (annualized)": alpha,
        "Beta": beta,
        "Information ratio": ratio(active.mean(), active.std(ddof=1)),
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
    fx = pd.Series([1.2, 1.3], index=pd.to_datetime(["2008-01-04", "2008-01-07"]))
    fx_values, fx_dates = asof_observations(fx, pd.to_datetime(["2008-01-06"]))
    assert np.isclose(fx_values[0], 1.2) and fx_dates[0] == pd.Timestamp("2008-01-04")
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
