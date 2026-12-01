"""Backtest and market-data utilities for the Global Golden Butterfly portfolio."""
import io
from types import SimpleNamespace

import numpy as np
import pandas as pd
import requests

try:
    import yfinance as yf
except ImportError:
    yf = None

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

ASSETS = {
    "IQQW.DE": {
        "name": "iShares MSCI World UCITS ETF (Dist)",
        "role": "Developed-market equity growth",
        "listings": [("IQQW.DE", "EUR"), ("IWRD.MI", "EUR"), ("IWRD.AS", "EUR"),
                     ("IDWR.L", "USD"), ("IWRD.L", "GBP"), ("IWRD.S", "USD")],
    },
    "VBR": {
        "name": "Vanguard Small-Cap Value ETF",
        "role": "US small-cap value exposure",
        "listings": [("VBR", "USD")],
    },
    "DLS": {
        "name": "WisdomTree International SmallCap Dividend Fund",
        "role": "Developed ex-US/Canada dividend-paying small caps",
        "listings": [("DLS", "USD")],
    },
    "IBCL.DE": {
        "name": "iShares Euro Government Bond 15–30yr UCITS ETF",
        "role": "Long-duration euro government bonds",
        "listings": [("IBCL.DE", "EUR"), ("IBGL.MI", "EUR"), ("IBGL.AS", "EUR"),
                     ("IBGL.L", "GBP")],
    },
    "IBCA.DE": {
        "name": "iShares Euro Government Bond 1–3yr UCITS ETF",
        "role": "Short-duration euro government bonds",
        "listings": [("IBCA.DE", "EUR"), ("IBGS.MI", "EUR"), ("IBGS.AS", "EUR"),
                     ("IBGS.L", "GBP")],
    },
    "VZLD.DE": {
        "name": "WisdomTree Physical Gold ETC",
        "role": "Physical gold",
        "listings": [("VZLD.DE", "EUR"), ("PHAU.MI", "EUR"), ("PHAU.AS", "EUR"),
                     ("PHAU.L", "USD"), ("PHGP.L", "GBP")],
    },
    "VTI": {
        "name": "Vanguard Total Stock Market ETF",
        "role": "Broad US equity exposure",
        "listings": [("VTI", "USD")],
    },
    "TLT": {
        "name": "iShares 20+ Year Treasury Bond ETF",
        "role": "Long-duration US Treasuries",
        "listings": [("TLT", "USD")],
    },
    "SHY": {
        "name": "iShares 1–3 Year Treasury Bond ETF",
        "role": "Short-duration US Treasuries",
        "listings": [("SHY", "USD")],
    },
    "GLD": {
        "name": "SPDR Gold Shares",
        "role": "Physical gold (US-listed trust)",
        "listings": [("GLD", "USD")],
    },
}

STRATEGY = "Global Golden Butterfly"
BENCHMARK = "Global 60/40"
PORTFOLIO_WEIGHTS = {
    STRATEGY: {
        "IQQW.DE": 0.20, "VBR": 0.10, "DLS": 0.10,
        "IBCL.DE": 0.20, "IBCA.DE": 0.20, "VZLD.DE": 0.20,
    },
    BENCHMARK: {"IQQW.DE": 0.60, "IBCL.DE": 0.20, "IBCA.DE": 0.20},
    "Global 40/60": {
        "IQQW.DE": 0.20, "VBR": 0.10, "DLS": 0.10,
        "IBCL.DE": 0.30, "IBCA.DE": 0.30,
    },
    "MSCI World": {"IQQW.DE": 1.00},
    "US Golden Butterfly": {
        "VTI": 0.20, "VBR": 0.20, "TLT": 0.20, "SHY": 0.20, "GLD": 0.20,
    },
}
TICKERS = list(ASSETS)
PORTFOLIOS = list(PORTFOLIO_WEIGHTS)
WEIGHTS = pd.DataFrame(PORTFOLIO_WEIGHTS).reindex(TICKERS).fillna(0.0)
NAMES = {ticker: details["name"] for ticker, details in ASSETS.items()}
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json,text/csv,*/*"})


# ---------------------------------------------------------------- data
def clean_series(series, name):
    values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    index = pd.DatetimeIndex(values.index)
    if index.tz is not None:
        index = index.tz_localize(None)
    values.index = index.normalize()
    values = values.sort_index()
    if values.empty or values.index.has_duplicates or not np.isfinite(values).all():
        raise ValueError(f"{name}: empty, duplicate or invalid observations")
    return values.rename(name)


def checked_prices(series, ticker):
    series = clean_series(series, ticker).loc[DOWNLOAD_START:END]
    if series.empty or (series <= 0).any():
        raise ValueError(f"{ticker}: empty or nonpositive price series")
    return series


def normalize_currency(series, actual, expected):
    if actual in ("GBp", "GBX", "GBX.") and expected == "GBP":
        return series / 100.0
    if actual != expected:
        raise ValueError(f"Currency mismatch: expected {expected}, provider returned {actual!r}")
    return series


def month_end_observations(series):
    rows = pd.DataFrame({"price": series, "observed_date": series.index})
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
        raise ValueError(
            f"missing/stale month-end closes ({int(bad.sum())} months): "
            + "; ".join(issues)
            + f". Available dates: {series.index.min().date()} to {series.index.max().date()}"
        )
    if (last["price"] <= 0).any():
        raise ValueError("nonpositive month-end observation")
    return last


def parse_yahoo_chart(payload, ticker, expected_currency, is_fx=False):
    chart = payload.get("chart", {})
    if chart.get("error"):
        raise ValueError(str(chart["error"]))
    results = chart.get("result") or []
    if not results:
        raise ValueError("Yahoo chart returned no result")
    item = results[0]
    meta = item.get("meta", {})
    indicators = item.get("indicators", {})
    timestamps = item.get("timestamp") or []
    if not timestamps:
        raise ValueError("Yahoo chart returned no timestamps")
    key = "quote" if is_fx else "adjclose"
    field = "close" if is_fx else "adjclose"
    blocks = indicators.get(key) or []
    values = blocks[0].get(field) if blocks else None
    if values is None or len(values) != len(timestamps):
        raise ValueError(f"{ticker}: missing or malformed {field} series")
    timezone = meta.get("exchangeTimezoneName") or "UTC"
    dates = pd.to_datetime(timestamps, unit="s", utc=True).tz_convert(timezone).tz_localize(None)
    series = pd.Series(values, index=dates, dtype=float)
    series = normalize_currency(series, meta.get("currency"), expected_currency)
    return checked_prices(series, ticker)


def yahoo_daily(ticker, currency, is_fx=False):
    """Fetch adjusted Yahoo prices with the optional yfinance and chart API readers."""
    errors = []
    if yf is not None:
        try:
            asset = yf.Ticker(ticker)
            history = asset.history(
                start=DOWNLOAD_START, end=DOWNLOAD_END, interval="1d",
                auto_adjust=True, actions=False, timeout=15,
            )
            if history.empty or "Close" not in history:
                raise ValueError("no adjusted closing prices returned")
            series = checked_prices(
                normalize_currency(history["Close"], asset.history_metadata.get("currency"), currency),
                ticker,
            )
            month_end_observations(series)
            return series, "Yahoo Finance / yfinance"
        except Exception as exc:
            errors.append(f"yfinance: {type(exc).__name__}: {exc}")

    params = {
        "period1": int((pd.Timestamp(DOWNLOAD_START, tz="UTC") - pd.Timedelta(days=1)).timestamp()),
        "period2": int((pd.Timestamp(DOWNLOAD_END, tz="UTC") + pd.Timedelta(days=1)).timestamp()),
        "interval": "1d",
        "events": "history",
        "includeAdjustedClose": "true",
    }
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        try:
            response = SESSION.get(
                f"https://{host}/v8/finance/chart/{ticker}", params=params, timeout=15,
            )
            response.raise_for_status()
            series = parse_yahoo_chart(response.json(), ticker, currency, is_fx)
            month_end_observations(series)
            return series, f"Yahoo Finance / chart API ({host})"
        except Exception as exc:
            errors.append(f"{host}: {type(exc).__name__}: {exc}")
    raise RuntimeError(f"{ticker}: " + " | ".join(errors))


def fred_daily(series_id):
    response = SESSION.get(
        "https://fred.stlouisfed.org/graph/fredgraph.csv",
        params={"id": series_id, "cosd": DOWNLOAD_START, "coed": END_DATE},
        timeout=20,
    )
    response.raise_for_status()
    frame = pd.read_csv(io.StringIO(response.text), index_col=0, parse_dates=True, na_values=["."])
    if series_id not in frame:
        raise ValueError(f"FRED did not return {series_id}")
    return clean_series(frame[series_id], series_id)


def ecb_daily(flow, key):
    response = SESSION.get(
        f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}",
        params={"format": "csvdata", "startPeriod": DOWNLOAD_START, "endPeriod": END_DATE},
        timeout=25,
    )
    response.raise_for_status()
    frame = pd.read_csv(io.StringIO(response.text))
    if not {"TIME_PERIOD", "OBS_VALUE"}.issubset(frame.columns):
        raise ValueError(f"Unexpected ECB format for {flow}/{key}")
    series = pd.Series(frame["OBS_VALUE"].to_numpy(), index=pd.to_datetime(frame["TIME_PERIOD"]))
    return clean_series(series, key)


def asof_rate(series, dates, max_days=5):
    return series.reindex(pd.DatetimeIndex(dates), method="ffill",
                          tolerance=pd.Timedelta(days=max_days))


def load_fx(currency):
    """Return units of foreign currency per EUR without future-date matching."""
    key = f"D.{currency}.EUR.SP00.A"
    providers = [("ECB " + key, lambda: ecb_daily("EXR", key))]
    if currency == "USD":
        providers.append(("FRED DEXUSEU", lambda: fred_daily("DEXUSEU")))
    providers.append((f"Yahoo EUR{currency}=X",
                      lambda: yahoo_daily(f"EUR{currency}=X", currency, is_fx=True)[0]))
    errors = []
    for label, fetch in providers:
        try:
            rates = fetch()
            month_end_observations(rates)
            if (rates <= 0).any():
                raise ValueError("nonpositive exchange rate")
            return rates, label
        except Exception as exc:
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
    raise RuntimeError(f"FX data unavailable for {currency}: " + " | ".join(errors))


def load_risk_free():
    errors = []
    key = "D.U2.EUR.4F.KR.DFR.LEV"
    providers = [
        ("FRED ECBDFR", lambda: fred_daily("ECBDFR")),
        ("ECB FM." + key, lambda: ecb_daily("FM", key)),
    ]
    for label, fetch in providers:
        try:
            rates = fetch()
            previous = asof_rate(rates, MONTH_ENDS[:-1], max_days=7)
            if previous.isna().any():
                raise ValueError("incomplete policy-rate observations before return months")
            monthly = pd.Series(
                previous.to_numpy() / 100 / PERIODS_PER_YEAR,
                index=MONTH_ENDS[1:],
                name="EUR risk-free proxy",
            )
            return monthly, label
        except Exception as exc:
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
    raise RuntimeError("Risk-free data unavailable: " + " | ".join(errors))


def load_market_data():
    prices, audit, fx_cache = {}, [], {}
    for asset, details in ASSETS.items():
        print(f"Loading {asset} ...", flush=True)
        failures = []
        for ticker, currency in details["listings"]:
            try:
                daily, source = yahoo_daily(ticker, currency)
                observations = month_end_observations(daily)
                values = observations["price"].copy()
                fx_source = "Not required (EUR listing)"
                if currency != "EUR":
                    if currency not in fx_cache:
                        fx_cache[currency] = load_fx(currency)
                    fx, fx_source = fx_cache[currency]
                    fx_at_close = asof_rate(fx, observations["observed_date"], max_days=7)
                    if fx_at_close.isna().any():
                        raise ValueError("missing contemporaneous exchange rate")
                    values = values / fx_at_close.to_numpy()
                if not np.isfinite(values).all() or (values <= 0).any():
                    raise ValueError("invalid EUR prices")
                prices[asset] = values
                audit.append({
                    "Asset": asset,
                    "Product": details["name"],
                    "Role": details["role"],
                    "Yahoo ticker used": ticker,
                    "Price source": source,
                    "Trading currency": currency,
                    "FX source": fx_source,
                    "First close": observations["observed_date"].iloc[0].date(),
                    "Last close": observations["observed_date"].iloc[-1].date(),
                    "Month-end observations": len(values),
                })
                print(f"  OK: {ticker} ({currency}), {len(values)} month-ends", flush=True)
                break
            except Exception as exc:
                failures.append(f"{ticker}: {type(exc).__name__}: {exc}")
                print(f"  Cannot use {ticker}: {exc}", flush=True)
        else:
            raise RuntimeError(
                f"Full sample unavailable for {asset}; no data were fabricated. "
                + " | ".join(failures)
            )

    prices = pd.DataFrame(prices, index=MONTH_ENDS)
    if prices.isna().any().any() or not np.isfinite(prices).all().all() or (prices <= 0).any().any():
        raise ValueError("The EUR price panel contains missing or invalid observations.")
    risk_free, rf_source = load_risk_free()
    returns = prices.pct_change(fill_method=None).iloc[1:]
    if not returns.index.equals(risk_free.index) or not np.isfinite(returns).all().all():
        raise ValueError("Monthly asset returns and EUR risk-free data are not completely aligned.")
    if (returns <= -1).any().any():
        raise ValueError("Invalid asset return at or below -100%.")
    return SimpleNamespace(
        prices=prices,
        returns=returns,
        risk_free=risk_free,
        audit=pd.DataFrame(audit).set_index("Asset"),
        risk_free_source=rf_source,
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
        holdings *= 1 + monthly_returns.to_numpy(dtype=float)
        fee = 0.0
        if date.month in rebalance_months and i < len(asset_returns) - 1:
            holdings, fee = rebalance(holdings, target, cost)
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
    assert ASSETS["GLD"]["listings"] == [("GLD", "USD")]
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
