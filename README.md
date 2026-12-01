# Global Golden Butterfly | Portfolio Lab

Financial Modeling, Group CH. Interactive historical backtest of the Global Golden Butterfly and four comparator portfolios, in EUR.

## Repository files

- `app.py`: investor-facing Streamlit dashboard, four tabs, and scenario controls (deployment entry point).
- `golden_butterfly.py`: market-data readers, backtest, portfolio assumptions and deterministic calculation checks.
- `requirements.txt`: Python dependencies.
- `README.md`: this guide.
- `.streamlit/config.toml`: light visual theme and accent color. Keep the hidden `.streamlit` directory in the repository root.

`golden_butterfly.py` replaces the old `trend_portfolio.py`. Remove the obsolete file from the repository; `app.py` imports `golden_butterfly`. The reference Jupyter notebook remains a standalone assignment deliverable.

## Run locally

Use Python 3.11 or 3.12. In the repository root containing `app.py`:

```bash
python -m pip install -r requirements.txt
python golden_butterfly.py
python -m streamlit run app.py
```

The second command runs deterministic calculation checks. Live execution requires internet access to the data providers. The app caches validated historical data for 24 hours and never fabricates missing prices. If any required ticker or API fails, the app displays a diagnostic and stops rather than silently changing the common sample.

## Deploy

Place the four main files and the `.streamlit/` directory in the GitHub repository root. On Streamlit Community Cloud select the repository, branch and `app.py` as the entry point. Grant graders access to the app and repository. Add both actual URLs to the notebook and prospectus before submission. No URLs are assumed to exist before deployment.

## Reference case (matches the reference notebook)

- Return period: February 2008 to November 2026; formation month-end January 2008.
- Five sleeves at 20% each: MSCI World, small caps, long-term euro government bonds, short-term euro government bonds, physical gold. The small-cap sleeve is split 50/50 between VBR and DLS (10% of the total portfolio each).
- Annual December month-end rebalancing; 10 basis points on gross purchases and sales.
- All portfolios in EUR; unhedged foreign-currency exposure. Monthly total-return proxies from adjusted closing prices. Risk-free proxy: ECB deposit facility rate known at the preceding month-end.
- Global 60/40 is the primary reference for alpha, beta and information ratio. Both Golden Butterfly portfolios hold the same physical gold ETC, VZLD (or an identical alternative listing).

## Adjustable assumptions

| Assumption | Options | Default | Scope |
| --- | --- | --- | --- |
| Portfolio allocation | Five sliders, 0–100% in 1 percentage point increments | 20% per sleeve | Strategy only; changing one slider redistributes the remainder proportionally across the other sleeves, rounding to integer percentages so the total is always 100%. If the other sleeves all have zero weight, split the remaining budget equally. |
| Rebalancing frequency | Monthly, Quarterly, Semi-annually, Annually, Never | Annually | All five portfolios. Scheduled calendar month-ends are after that month's return; no rebalance on the final observation. |
| Transaction costs | 0–0.50%, steps of 0.01 percentage points | 0.10% | All five portfolios; cost on gross purchases and sales at rebalances. Never means no modeled trading fees because initial and final trades are excluded. |
| Backtesting period | Start and end month, at least 12 consecutive monthly returns | Full sample | All five portfolios; target holdings established at the start of the selected window, wealth starts at 1. |
| Small-cap regional split | 0–100% US share of small caps, steps of 1 percentage point | 50% US / 50% international | Strategy only; VBR and DLS divide the small-cap sleeve, leaving its overall weight unchanged. |
| Benchmark selection | Global 60/40, Global 40/60, MSCI World, US Golden Butterfly | All selected | Display only. Global 60/40 remains the statistical reference even if hidden. If none are selected, the app displays Global 60/40. |

### Dashboard navigation

- **Overview:** four investor-relevant KPIs, full-width cumulative performance, three asset-class weights and a concise comparison with the Global 60/40 reference.
- **Portfolio Builder:** five sleeve-weight sliders, the small-cap regional split, the actual six target holdings, a donut chart and the history of drifting/rebalanced weights. Comparator target allocations can be expanded.
- **Risk & Returns:** six assignment measures and monthly maximum drawdown, downloadable numerical CSV, a return–volatility plot, drawdown history and metric definitions.
- **Methodology & Data:** reference versus selected assumptions, risk-free rate, data-source audit and limitations.

The sidebar contains return period, rebalancing frequency, trading costs and benchmark visibility. Click **Reset all to notebook** to restore every default assumption, including all comparators. **Reset allocation** in Portfolio Builder restores only the weights and small-cap split. The Overview indicates whether the selected assumptions match the notebook reference. All analytics remain in the unchanged `golden_butterfly.py` backend.

The benchmark target allocations never change with the strategy's weights or regional split. Global 40/60 matches the reference equity sleeve, not necessarily a customized scenario. For a comparison that isolates a gold-versus-bonds substitution, keep MSCI World and small caps at 20% each and the small-cap split at 50/50. Use 30% per bond sleeve and 0% gold to reproduce the 40/60 comparator. The US comparison jointly changes regional, duration and currency exposure.

Scenario analysis is not a forecast or investment recommendation. Changing assumptions does not retroactively choose optimal settings. The six required measures use the notebook definitions; month-end maximum drawdown is supplementary. Initial formation and final liquidation costs, taxes, advisory fees and explicit FX conversion fees are excluded. The code uses the same fixed terminal date rather than automatically extending the sample.

## Verification

The embedded checks cover the default allocation, the 100% allocation invariant, regional splits, rebalancing, modeled fees and regression measures. The notebook and app reference calculations have been compared on controlled test data. The redesigned interface uses the same calculation module. UI execution paths and Plotly figures were checked with synthetic test data; the actual Streamlit browser and live API run must still be checked after deployment. Before submission, record the group’s own checks and AI assistance in the prospectus and notebook.
