# Global Golden Butterfly | Portfolio Lab

Financial Modeling, Group CH. Interactive historical backtest of the Global Golden Butterfly and four comparator portfolios, in EUR. The app is aligned with the API-based reference notebook; it does not depend on a frozen notebook or separate data files.

## Repository and deployment

- `app.py`: Streamlit dashboard, four tabs and scenario controls (deployment entry point).
- `golden_butterfly.py`: fixed API data acquisition, validation, portfolio backtest and deterministic checks.
- `requirements.txt`: runtime dependencies; the numerical and acquisition packages match the reference notebook.
- `.streamlit/config.toml`: optional light-mode theme.
- `test_notebook_consistency.py`: optional offline regression test against the original assignment notebook.
- `README.md`: this guide.

Place the files in the GitHub repository root (preserve the hidden `.streamlit/` directory). The existing Streamlit deployment should continue to use `app.py` as its entry point. Commit the updated files and allow the deployment to rebuild. Check that the dashboard and repository are accessible to the graders without requiring your own account. The separate Jupyter notebook remains an assignment deliverable.

Existing project links:
- Streamlit: https://novafinancialmodelling.streamlit.app
- GitHub: https://github.com/C-Kuro833/Financial_Modelling

These are the URLs supplied in the assignment materials; deployment and public access must be checked by the group.

## Run locally

Use Python 3.11, 3.12 or 3.13 (the notebook was run with Python 3.13). From the repository root:

```bash
python -m pip install -r requirements.txt
python golden_butterfly.py
python -m streamlit run app.py
```

The second command runs deterministic calculation checks without contacting the market-data providers. Running the dashboard requires internet access. It caches the validated historical panel for 24 hours. If a fixed source is unavailable after retries, it reports an error instead of substituting a different listing, changing the sample or fabricating prices.

## Notebook reference case (app default)

| Assumption | Reference |
| --- | --- |
| Return period | February 2008 to November 2026, 226 monthly returns |
| Formation date | 31 January 2008, normalized portfolio wealth = 1 |
| Strategy | Five sleeves at 20% each; small-cap sleeve split 50/50 between VBR and DLS |
| Rebalancing | Annual, December month-end, after that month's return |
| Trading cost | 0.10% (10 bps) of gross purchases and sales; no initial or final trading costs |
| Base currency | EUR, no FX hedging |
| Statistical benchmark | Global 60/40 |
| Starting capital shown | EUR 1 (adjustable) |

**Reset to notebook reference** restores the full reference period, allocation, small-cap split, annual rebalancing, trading cost, starting capital and all four comparator portfolios.

### Fixed reference data

All ten price series are daily adjusted closing prices retrieved through Yahoo Finance using `yfinance==0.2.66`. The notebook's internal asset identifiers are retained, but the app displays the actual exchange listings used in the audit and holdings tables.

| Asset | Fixed Yahoo ticker | Trading currency |
| --- | --- | --- |
| MSCI World | IQQW.DE | EUR |
| US small-cap value | VBR | USD |
| International small-cap dividend | DLS | USD |
| Long euro government bonds | IBGL.MI | EUR |
| Short euro government bonds | IBGS.MI | EUR |
| WisdomTree Physical Gold | PHAU.L | USD |
| US total market | VTI | USD |
| Long US Treasuries | TLT | USD |
| Short US Treasuries | SHY | USD |
| SPDR Gold Shares | GLD | USD |

The app downloads the same date window and uses the same month-end observation and validation rules as the notebook. USD prices are divided by Yahoo Finance `EURUSD=X` (unadjusted daily close, USD per EUR) on or before each actual security observation date. The risk-free proxy is the ECB deposit facility rate, series `FM.D.U2.EUR.4F.KR.DFR.LEV`, observed on or before the preceding month-end, divided by 100 and 12. The permitted lag is seven calendar days. There are no alternative price listings, FX providers or risk-free series. The sample ends on 30 November 2026; it is not extended automatically.

The API retrieval timestamp is displayed in Methodology & Data. **Matching data sources, calculation rules and dependency versions does not guarantee identical historical data vintages.** Provider revisions or corrections since the prospectus capture can change results. The app computes its own values from API data, not hard-coded prospectus results.

## Adjustable assumptions

| Assumption | Options | Default | Scope |
| --- | --- | --- | --- |
| Portfolio allocation | Five sliders (0–100%, integer steps) or direct manual weights totaling 100% | 20% per sleeve | Strategy only; sliders proportionally redistribute the remaining weights |
| Rebalancing | Monthly, Quarterly, Semi-annually, Annually, Never | Annually | All five portfolios; no final-observation rebalance |
| Transaction costs | 0–0.50%, steps of 0.01 percentage points | 0.10% | All portfolios; no modeled trades for buy and hold |
| Backtest period | Any start/end month with at least 12 consecutive returns | Feb 2008–Nov 2026 | All portfolios; fresh target holdings at formation |
| Small-cap split | 0–100% US share of small caps | 50% US / 50% international | Strategy only; total small-cap sleeve unchanged |
| Starting capital | EUR 1 or more | EUR 1 | Scales ending EUR amounts, not returns or ratios |
| Benchmark selection | Global 60/40, Global 40/60, MSCI World, US Golden Butterfly | All selected | Display only; Global 60/40 remains the statistical reference |

**Reset allocation** restores only the weights and small-cap split. Benchmarks retain fixed allocations even when the strategy changes. Global 40/60 matches the reference equity sleeve, not necessarily a customized scenario. Setting MSCI World and small caps to 20% each, long and short bonds to 30% each, gold to 0% and the small-cap split to 50/50 reproduces the Global 40/60 allocation. The US comparison jointly changes regional exposure, duration, currency and gold product.

### Dashboard navigation

- **Overview:** five KPI cards, normalized cumulative wealth (starts at 1, just like the notebook), comparison end values and the five sleeve weights.
- **Portfolio Builder:** sliders, manual weights, regional split, actual holdings, donut and drifting/rebalanced weights.
- **Risk & Returns:** all ten notebook measures, numerical CSV export, return–volatility plot, drawdowns and metric definitions.
- **Methodology & Data:** reference versus selected assumptions, actual API sources, retrieval time and limitations.

All metrics use aligned monthly net EUR returns. Alpha and beta use an excess-return regression against Global 60/40; the information ratio uses active returns against the same benchmark. The app includes the same CAGR, maximum drawdown, worst 12-month return and Sortino ratio as the notebook. No deposits, withdrawals, taxes, advisory fees, explicit FX conversion fees or intra-month losses are modeled.

## Verification

The embedded checks cover allocation, slider redistribution, rebalancing frequencies, costs, FX alignment and performance metrics. The optional test script compares the app directly against the original API-based notebook using identical deterministic synthetic API responses. No synthetic data enter the deployed app.

```bash
python test_notebook_consistency.py /path/to/assignment.ipynb
```

During this revision the test passed with exact equality for all 2,270 EUR price observations, 2,260 asset returns, 226 risk-free returns, 1,130 portfolio returns, 1,135 wealth observations, 50 metric entries (including the undefined benchmark information ratio), modeled fees and post-trade weights. Invalid snapshots were rejected and all five rebalancing frequencies were tested. These are controlled tests, not evidence that the actual historical API data were independently retrieved. The live Streamlit browser and live API run still need to be verified after deployment. Check the full reference scenario against a fresh run of the assignment notebook and record the checks actually performed in the group's AI disclosure.
