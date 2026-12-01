"""Investor-facing Streamlit dashboard for the Global Golden Butterfly.

The UI only collects assumptions and presents the shared backend's results.
All investment calculations and live-data validation remain in golden_butterfly.py.
"""
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import golden_butterfly as gb

st.set_page_config(
    page_title="Global Golden Butterfly | Portfolio Lab",
    page_icon="🦋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# One visual language across the dashboard. No remote fonts or image assets.
INK = "#172A3A"
MUTED = "#627588"
GRID = "#E3E9EF"
TEAL = "#28776E"
GOLD = "#BC933F"
COLORS = {
    gb.STRATEGY: "#087F73",
    gb.BENCHMARK: "#596A7F",
    "Global 40/60": "#895F9E",
    "MSCI World": "#D17A22",
    "US Golden Butterfly": "#386CB0",
}
ASSET_COLORS = {
    "IQQW.DE": "#3568A8", "VBR": "#D9822B", "DLS": "#9668A5",
    "IBCL.DE": "#168477", "IBCA.DE": "#57998C", "VZLD.DE": "#C39A2B",
}
SHORT_NAMES = {
    "IQQW.DE": "MSCI World", "VBR": "US small-cap value", "DLS": "International small caps",
    "IBCL.DE": "Long-term euro bonds", "IBCA.DE": "Short-term euro bonds", "VZLD.DE": "Physical gold",
}
SLEEVE_LABELS = ("MSCI World equities", "Small-cap equities", "Long-term euro bonds",
                 "Short-term euro bonds", "Physical gold")
PERCENT_ROWS = {"Annualized average return", "Annualized volatility", "Alpha (annualized)", "Maximum drawdown"}
PLOT_CONFIG = {"displaylogo": False, "scrollZoom": False, "responsive": True,
               "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
BENCHMARK_OPTIONS = [name for name in gb.PORTFOLIOS if name != gb.STRATEGY]

st.markdown("""
<style>
:root {
  --ink:#172a3a; --muted:#627588; --line:#e3e9ef; --teal:#28776e;
  --page:#f6f8fa; --surface:#fff; --shadow-soft:0 3px 10px rgba(23,42,58,0.045);
  --shadow-card:0 8px 22px rgba(23,42,58,0.055);
}
.stApp { background:var(--page); }
.block-container { max-width:1420px; padding:1.25rem 2.4rem 3rem; }
section[data-testid="stSidebar"] {
  background:linear-gradient(180deg,#fafcfd 0%,#f2f6f7 100%);
  border-right:1px solid var(--line);
  box-shadow:2px 0 16px rgba(23,42,58,0.035);
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding:0.8rem 0.6rem 1rem; }
section[data-testid="stSidebar"] h3 { font-size:1.04rem; letter-spacing:-0.015em; }
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { font-size:0.8rem; }
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { font-size:0.85rem; font-weight:550; }
[data-testid="stHeader"] { background:rgba(248,250,252,0.96); }
h1,h2,h3 { letter-spacing:-0.035em; color:var(--ink); }
h2 { font-size:1.45rem; }
h3 { font-size:1.12rem; }
.gb-masthead {
  padding:0.62rem 1.05rem;
  border:1px solid #e4ebed; border-left:3px solid rgba(40,119,110,0.56);
  border-radius:12px; margin-bottom:0.55rem;
  background:linear-gradient(118deg,#fff 0%,#f8fbfa 100%);
  box-shadow:var(--shadow-soft);
}
.gb-kicker { color:var(--teal); font-size:0.68rem; font-weight:700; letter-spacing:0.13em; text-transform:uppercase; margin-bottom:0.35rem; }
.gb-masthead h1 { font-size:clamp(1.45rem,2.3vw,2rem); line-height:1.12; margin:0; font-weight:740; }
.gb-context { display:flex; flex-wrap:wrap; gap:0.4rem 0.55rem; font-size:0.79rem; color:var(--muted); margin:0.45rem 0 1rem; line-height:1.5; }
.gb-context strong { color:var(--ink); font-weight:650; }
.gb-context span {
  display:inline-block; padding:0.22rem 0.62rem; border-radius:999px;
  border:1px solid #e6ecef; background:rgba(255,255,255,0.82);
  box-shadow:0 1px 3px rgba(23,42,58,0.035);
}
.gb-panel-title { font-size:1rem; color:var(--ink); font-weight:650; margin:0.15rem 0 0.25rem; }
.gb-panel-subtitle { font-size:0.82rem; color:var(--muted); line-height:1.5; margin:0 0 0.75rem; }
[data-testid="stVerticalBlockBorderWrapper"] {
  border:1px solid var(--line) !important; border-radius:14px;
  background:var(--surface); box-shadow:var(--shadow-soft);
  transition:box-shadow 160ms ease, transform 160ms ease;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover {
  box-shadow:var(--shadow-card); transform:translateY(-1px);
}
[data-testid="stLayoutWrapper"]:has(> div[data-testid="stVerticalBlockBorderWrapper"]) { border-color:var(--line); }
[data-testid="stMetric"] {
  background:linear-gradient(145deg,#fff 0%,#fbfcfd 100%);
  border:1px solid var(--line); border-radius:14px; padding:0.9rem 1rem;
  min-height:110px; box-shadow:var(--shadow-soft);
  transition:box-shadow 160ms ease, transform 160ms ease;
}
[data-testid="stMetric"]:hover { box-shadow:var(--shadow-card); transform:translateY(-2px); }
[data-testid="stMetricLabel"] { color:var(--muted); font-size:0.79rem; }
[data-testid="stMetricValue"] { font-size:clamp(1.25rem,2.1vw,1.9rem); font-variant-numeric:tabular-nums; letter-spacing:-0.04em; font-weight:660; }
[data-testid="stMetricDelta"] { font-size:0.73rem; }
.stTabs [data-baseweb="tab-list"] { gap:1.2rem; border-bottom:1px solid var(--line); }
.stTabs [data-baseweb="tab"] {
  font-size:0.89rem; font-weight:600; padding:0.8rem 0.65rem;
  border-radius:8px 8px 0 0; background:transparent;
  transition:background 140ms ease, color 140ms ease;
}
.stTabs [data-baseweb="tab"]:hover { color:var(--teal); background:rgba(40,119,110,0.055); }
.stTabs [data-baseweb="tab"][aria-selected="true"] { color:var(--teal); }
.stTabs [data-baseweb="tab-highlight"] { background:var(--teal); height:2px; }
.stTabs [role="tabpanel"] { padding-top:0.8rem; }
[data-baseweb="input"]:focus-within, [data-baseweb="select"]:focus-within {
  box-shadow:0 0 0 3px rgba(40,119,110,0.13); border-radius:9px;
}
[data-testid="stDataFrame"] {
  border:1px solid var(--line); border-radius:10px; overflow:hidden;
  box-shadow:var(--shadow-soft);
}
.stButton > button,.stDownloadButton > button {
  border-radius:9px; font-size:0.85rem; font-weight:600;
  transition:box-shadow 140ms ease, transform 140ms ease, border-color 140ms ease;
}
.stButton > button:hover,.stDownloadButton > button:hover {
  transform:translateY(-1px); box-shadow:0 4px 12px rgba(23,42,58,0.10);
  border-color:#b9cbc8;
}
[data-testid="stCaptionContainer"] { color:var(--muted); }
.gb-legend { display:flex; gap:0.7rem 1rem; flex-wrap:wrap; color:var(--muted); font-size:0.79rem; margin:0.45rem 0; }
.gb-swatch { display:inline-block; height:8px; width:8px; border-radius:2px; margin-right:5px; }
.gb-footer { color:var(--muted); font-size:0.74rem; border-top:1px solid var(--line); padding-top:0.85rem; margin-top:1.5rem; line-height:1.5; }
@media (max-width:760px) {
  .block-container { padding:0.85rem 1rem 2rem; }
  .gb-masthead { padding:0.58rem 0.8rem; border-radius:10px; }
  .gb-masthead h1 { font-size:1.5rem; }
  .gb-context { gap:0.3rem 0.75rem; }
  .stTabs [data-baseweb="tab-list"] { gap:0.7rem; }
  .stTabs [data-baseweb="tab"] { font-size:0.81rem; }
  [data-testid="stMetric"] { min-height:90px; padding:0.65rem; }
  [data-testid="stVerticalBlockBorderWrapper"]:hover,[data-testid="stMetric"]:hover {
    transform:none; box-shadow:var(--shadow-soft);
  }
}
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=24 * 3600, show_spinner="Loading and validating historical market data...")
def get_market_data():
    return gb.load_market_data()


@st.cache_data(max_entries=64, show_spinner=False)
def run_backtest(returns, risk_free, cost, start, end, sleeve_weights, small_cap_us, frequency):
    return gb.run_backtests(returns, risk_free, cost=cost, period=(start, end),
                            sleeve_weights=sleeve_weights, small_cap_us=small_cap_us,
                            rebalance_frequency=frequency)


def fmt(value, percent=False):
    if not math.isfinite(float(value)):
        return "N/A"
    return f"{value:.2%}" if percent else f"{value:.2f}"


def difference(value, reference, percent=False):
    if not math.isfinite(float(value)) or not math.isfinite(float(reference)):
        return None
    delta = value - reference
    return f"{delta * 100:+.2f} pp vs 60/40" if percent else f"{delta:+.2f} vs 60/40"


def panel_heading(title, subtitle=None):
    # Titles/subtitles are fixed app strings or trusted numerical output, not raw user text.
    html = f'<div class="gb-panel-title">{title}</div>'
    if subtitle:
        html += f'<div class="gb-panel-subtitle">{subtitle}</div>'
    st.markdown(html, unsafe_allow_html=True)


def style_chart(fig, height=350, legend=True, ytitle=None, yformat=None, xtitle=None, xformat=None):
    fig.update_layout(
        template="plotly_white", height=height, autosize=True,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial, sans-serif", size=12, color=INK),
        margin=dict(l=12, r=18, t=20, b=85 if legend else 45),
        hovermode="x unified", hoverlabel=dict(bgcolor="white", font_color=INK),
        showlegend=legend,
        legend=dict(orientation="h", x=0, xanchor="left", y=-0.16, yanchor="top",
                    font=dict(size=11), traceorder="normal"),
        xaxis=dict(title=xtitle, tickformat=xformat, showgrid=False, linecolor=GRID,
                   tickfont=dict(color=MUTED), automargin=True),
        yaxis=dict(title=ytitle, tickformat=yformat, showgrid=True, gridcolor=GRID,
                   zeroline=False, tickfont=dict(color=MUTED), automargin=True),
    )
    return fig


def plot(fig, key):
    st.plotly_chart(fig, width="stretch", theme=None, config=PLOT_CONFIG, key=key)


def line_chart(frame, names, kind):
    fig = go.Figure()
    for name in names:
        is_strategy = name == gb.STRATEGY
        ytext = "%{y:.2%}" if kind == "drawdown" else "EUR %{y:,.2f}"
        fig.add_trace(go.Scatter(
            x=frame.index, y=frame[name], mode="lines", name=name,
            line=dict(color=COLORS[name], width=3 if is_strategy else 1.65,
                      dash="dash" if name == gb.BENCHMARK else "solid"),
            hovertemplate="%{x|%b %Y}<br>" + ytext + "<extra>%{fullData.name}</extra>",
        ))
    if kind == "drawdown":
        style_chart(fig, height=350, ytitle="Loss from prior peak", yformat=".0%")
        fig.add_hline(y=0, line_width=1, line_color=GRID)
    else:
        style_chart(fig, height=405, ytitle="Portfolio value (EUR)", yformat=",.2f")
        if not frame.empty:
            fig.add_hline(y=float(frame[names[0]].iloc[0]), line_width=1,
                          line_color="#A7B3BF", line_dash="dot")
    return fig


def allocation_donut(target):
    positive = target[target > 0]
    fig = go.Figure(go.Pie(
        labels=[SHORT_NAMES[t] for t in positive.index], values=positive.values,
        marker=dict(colors=[ASSET_COLORS[t] for t in positive.index], line=dict(color="#FFFFFF", width=2)),
        hole=0.73, sort=False, direction="clockwise", rotation=0,
        textinfo="none", hovertemplate="%{label}<br>%{percent}<extra></extra>",
    ))
    fig.update_layout(height=250, showlegend=False, margin=dict(l=5, r=5, t=7, b=7),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(color=INK),
                      annotations=[dict(text="<b>100%</b><br><span style='font-size:12px;color:#627588'>invested</span>",
                                        x=.5, y=.5, showarrow=False, font=dict(size=25))])
    return fig


def risk_return_chart(metrics, names):
    fig = go.Figure()
    for name in names:
        fig.add_trace(go.Scatter(
            x=[metrics.at["Annualized volatility", name]],
            y=[metrics.at["Annualized average return", name]],
            name=name, mode="markers", marker=dict(color=COLORS[name], size=15 if name == gb.STRATEGY else 11,
                                                      line=dict(color="white", width=1.5)),
            hovertemplate="Volatility: %{x:.2%}<br>Return: %{y:.2%}<extra>%{fullData.name}</extra>",
        ))
    style_chart(fig, height=330, ytitle="Annualized average return", yformat=".0%",
                xtitle="Annualized volatility", xformat=".0%")
    fig.update_layout(hovermode="closest", xaxis=dict(showgrid=True, gridcolor=GRID, rangemode="tozero"))
    return fig


# Compact page title.
st.markdown("""
<div class="gb-masthead">
  <h1>Global Golden Butterfly</h1>
</div>
""", unsafe_allow_html=True)

try:
    data = get_market_data()
except Exception as err:
    st.error("Historical market data could not be loaded or validated. No missing prices have been fabricated.")
    st.caption("Check your internet connection and the data providers, then try again.")
    if st.button("Retry market data", key="retry_data"):
        get_market_data.clear()
        st.rerun()
    with st.expander("Technical details"):
        st.exception(err)
    st.stop()

months = data.returns.index
month_labels = [date.strftime("%b %Y") for date in months]
label_to_date = dict(zip(month_labels, months))
SLEEVE_KEYS = tuple(f"sleeve_{i}" for i in range(len(gb.SLEEVES)))
MANUAL_WEIGHT_KEYS = tuple(f"manual_sleeve_{i}" for i in range(len(gb.SLEEVES)))
ALLOCATION_BASIS_KEY = "sleeve_weight_basis"
SPLIT_KEY = "small_cap_us_pct"
FREQ_KEY = "rebalance_frequency"
COST_KEY = "trading_cost_pct"
CAPITAL_KEY = "starting_capital"
DEFAULT_STARTING_CAPITAL = 100.0
PERIOD_KEY = "analysis_period"
BENCH_KEY = "visible_benchmarks"
DEFAULT_PERIOD = (month_labels[0], month_labels[-1])


def valid_period(value):
    return (isinstance(value, (tuple, list)) and len(value) == 2 and
            all(isinstance(label, str) and label in label_to_date for label in value))


def reset_allocation():
    for key, weight in zip(SLEEVE_KEYS, gb.DEFAULT_SLEEVE_WEIGHTS):
        value = int(round(100 * weight))
        st.session_state[key] = value
    for key, weight in zip(MANUAL_WEIGHT_KEYS, gb.DEFAULT_SLEEVE_WEIGHTS):
        st.session_state[key] = int(round(100 * weight))
    st.session_state[ALLOCATION_BASIS_KEY] = tuple(100 * weight for weight in gb.DEFAULT_SLEEVE_WEIGHTS)
    st.session_state[SPLIT_KEY] = int(round(100 * gb.DEFAULT_SMALL_CAP_US))


def reset_reference():
    reset_allocation()
    st.session_state[FREQ_KEY] = gb.DEFAULT_REBALANCE
    st.session_state[COST_KEY] = round(gb.COST * 100, 2)
    st.session_state[CAPITAL_KEY] = DEFAULT_STARTING_CAPITAL
    if PERIOD_KEY in st.session_state:
        del st.session_state[PERIOD_KEY]
    st.session_state[BENCH_KEY] = BENCHMARK_OPTIONS.copy()


def balance_sliders(changed_index):
    current = tuple(st.session_state[key] for key in SLEEVE_KEYS)
    # Keep fractional targets separate from displayed integers to avoid rounding drift.
    basis = st.session_state[ALLOCATION_BASIS_KEY]
    changed_value = current[changed_index]
    remaining = 100 - changed_value
    other_indices = [i for i in range(len(SLEEVE_KEYS)) if i != changed_index]
    basis_total = sum(basis[i] for i in other_indices)
    exact = list(basis)
    exact[changed_index] = changed_value
    for i in other_indices:
        exact[i] = (remaining * basis[i] / basis_total if basis_total > 0
                    else remaining / len(other_indices))
    adjusted = gb.redistribute_percentages(exact, changed_index, changed_value)
    st.session_state[ALLOCATION_BASIS_KEY] = tuple(exact)
    for key, weight in zip(SLEEVE_KEYS, adjusted):
        st.session_state[key] = weight
    for key, weight in zip(MANUAL_WEIGHT_KEYS, adjusted):
        st.session_state[key] = weight


def apply_manual_weight():
    values = tuple(st.session_state[key] for key in MANUAL_WEIGHT_KEYS)
    for key, value in zip(SLEEVE_KEYS, values):
        st.session_state[key] = value
    st.session_state[ALLOCATION_BASIS_KEY] = tuple(float(value) for value in values)


# Initialise widget state once. Widget callbacks run before the next script pass.
for key, weight in zip(SLEEVE_KEYS, gb.DEFAULT_SLEEVE_WEIGHTS):
    if key not in st.session_state:
        st.session_state[key] = int(round(weight * 100))
for key, slider_key in zip(MANUAL_WEIGHT_KEYS, SLEEVE_KEYS):
    if key not in st.session_state:
        st.session_state[key] = st.session_state[slider_key]
if ALLOCATION_BASIS_KEY not in st.session_state:
    st.session_state[ALLOCATION_BASIS_KEY] = tuple(st.session_state[key] for key in SLEEVE_KEYS)
for key, default in {
    SPLIT_KEY: int(round(gb.DEFAULT_SMALL_CAP_US * 100)),
    FREQ_KEY: gb.DEFAULT_REBALANCE,
    COST_KEY: round(gb.COST * 100, 2),
    CAPITAL_KEY: DEFAULT_STARTING_CAPITAL,
    BENCH_KEY: BENCHMARK_OPTIONS.copy(),
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

period_state_was_reset = (PERIOD_KEY in st.session_state and
                          not valid_period(st.session_state[PERIOD_KEY]))
if period_state_was_reset:
    del st.session_state[PERIOD_KEY]

with st.sidebar:
    st.markdown("<div class='gb-kicker'>Scenario controls</div>", unsafe_allow_html=True)
    st.markdown("### Backtest settings")
    st.caption("Set the common test window and trading rules. To customize asset weights, open Portfolio Builder.")
    st.button("Reset all to notebook", on_click=reset_reference, width="stretch", key="reset_reference")
    period = st.select_slider("Return period", options=month_labels, value=DEFAULT_PERIOD, key=PERIOD_KEY,
                             help="Every portfolio starts at 1 at the preceding month-end. At least 12 monthly returns are required.")
    if not valid_period(period):
        period = DEFAULT_PERIOD
        period_state_was_reset = True
    if period_state_was_reset:
        st.caption("The saved return period was invalid and has been reset to the full history.")
    frequency = st.selectbox("Rebalancing frequency", list(gb.REBALANCE_MONTHS), key=FREQ_KEY,
                             help="Applied equally to every portfolio. Never means buy and hold.")
    trading_cost_pct = st.slider("Trading cost (%)", min_value=0.0, max_value=0.50,
                                 step=0.01, format="%.2f%%", key=COST_KEY,
                                 help="Cost on gross purchases and sales. 0.10% equals 10 basis points.")
    starting_capital = st.number_input("Starting capital (EUR)", min_value=1.0, step=100.0,
                                       format="%.2f", key=CAPITAL_KEY,
                                       help="Scales the displayed wealth history; deposits and withdrawals are not modeled.")
    if frequency == "Never":
        st.caption("No rebalancing trades. Initial and final trades are excluded.")
    st.divider()
    st.markdown("### Compare portfolios")
    selected_benchmarks = st.multiselect("Benchmarks to show", BENCHMARK_OPTIONS, key=BENCH_KEY,
                                         help="Display only; Global 60/40 remains the statistical reference.")
    if not selected_benchmarks:
        st.caption("No comparator selected. Global 60/40 is shown by default.")
    st.caption("Fixed statistical reference: Global 60/40. All returns in EUR.")
    st.divider()
    st.caption(f"Validated history: {months[0]:%b %Y} to {months[-1]:%b %Y}. Data refreshed when the 24-hour cache expires.")

visible_benchmarks = selected_benchmarks or [gb.BENCHMARK]
visible_portfolios = [name for name in gb.PORTFOLIOS if name == gb.STRATEGY or name in visible_benchmarks]

# Render the allocation controls before the calculation, even though the Builder
# is the second tab. Streamlit executes every tab on each rerun, so Overview always
# uses the latest widget values. Output is still displayed in the declared tab order.
context_slot = st.empty()
overview, builder, risk, methodology = st.tabs(["Overview", "Portfolio Builder", "Risk & Returns", "Methodology & Data"])
with builder:
    st.subheader("Build your allocation")
    st.caption("Explore a historical scenario, not an optimized recommendation. Benchmarks retain their fixed allocations.")
    inputs_col, composition_col = st.columns([1.05, 1], gap="large")
    with inputs_col:
        with st.container(border=True):
            panel_heading("Five investment sleeves", "Changing one weight proportionally redistributes the other four. Total weights always equal 100%.")
            st.button("Reset allocation", on_click=reset_allocation, width="stretch", key="reset_allocation")
            sleeve_pct = tuple(st.slider(label, min_value=0, max_value=100, step=1, format="%d%%",
                                         key=key, on_change=balance_sliders, args=(i,))
                               for i, (label, key) in enumerate(zip(SLEEVE_LABELS, SLEEVE_KEYS)))
            world_pct, small_pct, long_pct, short_pct, gold_pct = sleeve_pct
            st.markdown(f"**Total target weight: {sum(sleeve_pct)}%**")
            st.divider()
            panel_heading("Manual weight entry", "Enter each sleeve directly. Manual values must add up to 100%; they are not redistributed.")
            manual_columns = st.columns(2)
            for i, (label, key) in enumerate(zip(SLEEVE_LABELS, MANUAL_WEIGHT_KEYS)):
                with manual_columns[i % len(manual_columns)]:
                    st.number_input(f"{label} (%)", min_value=0, max_value=100, step=1, format="%d",
                                    key=key, on_change=apply_manual_weight)
            if sum(sleeve_pct) != 100:
                st.warning(f"Manual portfolio weights currently total {sum(sleeve_pct)}%. Adjust them to 100% to run the backtest.")
            st.divider()
            panel_heading("Small-cap regional split", "Only changes the mix within the small-cap sleeve.")
            us_pct = st.slider("US share of small caps", 0, 100, step=1, format="%d%%", key=SPLIT_KEY,
                               help="The remaining share is allocated to DLS. Neither holding is currency hedged.")
            st.caption(f"VBR {us_pct}% / DLS {100 - us_pct}% of small caps. Effective portfolio weights: {small_pct * us_pct / 100:.2f}% and {small_pct * (100-us_pct) / 100:.2f}%.")

sleeve_weights = tuple(v / 100 for v in sleeve_pct)
small_cap_us = us_pct / 100
transaction_cost = trading_cost_pct / 100
cost_bps = round(transaction_cost * 10000)
start_date, end_date = (label_to_date[label] for label in period)
month_span = (end_date.year - start_date.year) * 12 + end_date.month - start_date.month
reference_case = (sleeve_pct == (20, 20, 20, 20, 20) and us_pct == 50 and
                  frequency == gb.DEFAULT_REBALANCE and math.isclose(transaction_cost, gb.COST) and
                  tuple(period) == (month_labels[0], month_labels[-1]))
scenario_label = "Notebook reference" if reference_case else "Custom scenario"
rebalance_label = "Buy & hold" if frequency == "Never" else frequency
context_slot.markdown(
    f'<div class="gb-context"><span><strong>{scenario_label}</strong></span>'
    f'<span>{start_date:%b %Y} – {end_date:%b %Y}</span><span>{starting_capital:,.2f} EUR start capital</span>'
    f'<span>{rebalance_label}</span><span>{cost_bps} bps trading cost</span></div>',
    unsafe_allow_html=True,
)

with builder:
    with composition_col:
        with st.container(border=True):
            if sum(sleeve_pct) == 100:
                panel_heading("Selected portfolio", "Target weights at inception and scheduled rebalances.")
                # Target composition depends only on assumptions, not on the return window.
                target = gb.build_weights(sleeve_weights, small_cap_us)[gb.STRATEGY]
                plot(allocation_donut(target), "target_donut")
                tickers = list(SHORT_NAMES)
                holdings = pd.DataFrame({"Asset": [SHORT_NAMES[t] for t in tickers],
                                         "Ticker": tickers,
                                         "Target": target.loc[tickers].to_numpy()})
                st.dataframe(holdings, width="stretch", hide_index=True,
                             column_config={"Target": st.column_config.NumberColumn("Weight", format="percent")})
                st.caption("VBR and DLS are US-listed historical instruments; EU retail access may be restricted.")
            else:
                st.info("Enter manual sleeve weights totaling 100% to preview the selected portfolio.")

# Manual entries remain editable, but backtests require a fully invested allocation.
if sum(sleeve_pct) != 100:
    st.warning("The portfolio weights must total 100% before performance can be calculated.")
    st.stop()

# Keep controls and allocation visible even for a return window that is too short.
if month_span < 11:
    with overview:
        st.warning("Select at least 12 consecutive return months in the sidebar.")
    with risk:
        st.warning("Performance measures require a test window of at least 12 months.")
    with methodology:
        st.caption("Choose a valid return window to view the complete scenario methodology and data audit.")
    st.stop()
try:
    result = run_backtest(data.returns, data.risk_free, transaction_cost,
                          str(start_date.date()), str(end_date.date()), sleeve_weights, small_cap_us, frequency)
except Exception as err:
    st.error("The selected backtest could not be completed.")
    with st.expander("Technical details"):
        st.exception(err)
    st.stop()

metrics = result.metrics[visible_portfolios]
strategy = result.metrics[gb.STRATEGY]
benchmark = result.metrics[gb.BENCHMARK]
wealth = result.wealth * starting_capital
selected_months = result.returns.index
drawdown = wealth.div(wealth.cummax()) - 1

with overview:
    st.subheader("Investment overview")
    st.caption(f"{len(selected_months)} monthly returns · Net of modeled rebalancing costs · Historical simulation, not a forecast")
    cards = st.columns(4, gap="small")
    for col, metric, label, is_pct, lower_better in zip(
        cards,
        ["Annualized average return", "Annualized volatility", "Sharpe ratio", "Maximum drawdown"],
        ["Average return p.a.", "Volatility p.a.", "Sharpe ratio", "Max. drawdown"],
        [True, True, False, True], [False, True, False, False],
    ):
        col.metric(label, fmt(strategy[metric], is_pct),
                   delta=difference(strategy[metric], benchmark[metric], is_pct),
                   delta_color="inverse" if lower_better else "normal")
    st.caption("KPI differences are versus Global 60/40. Return is the annualized arithmetic average, not CAGR; drawdown uses month-end values. 'pp' denotes percentage points.")
    ending_values = st.columns(2)
    ending_values[0].metric("Global Golden Butterfly end value",
                            f"{wealth[gb.STRATEGY].iloc[-1]:,.2f} EUR",
                            delta=f"{wealth[gb.STRATEGY].iloc[-1] - starting_capital:+,.2f} EUR")
    ending_values[1].metric("Global 60/40 end value",
                            f"{wealth[gb.BENCHMARK].iloc[-1]:,.2f} EUR",
                            delta=f"{wealth[gb.BENCHMARK].iloc[-1] - starting_capital:+,.2f} EUR")
    with st.container(border=True):
        panel_heading("Historical capital development",
                      f"Each selected portfolio begins with {starting_capital:,.2f} EUR. No deposits or withdrawals are included.")
        plot(line_chart(wealth, visible_portfolios, "wealth"), "wealth_chart")
    left, right = st.columns([1, 1], gap="medium")
    with left:
        with st.container(border=True):
            panel_heading("Current target allocation", "Equity, fixed income and gold in the selected scenario.")
            equity, bonds = world_pct + small_pct, long_pct + short_pct
            groups = [("Equity", equity, "#365C86"), ("Bonds", bonds, TEAL), ("Gold", gold_pct, GOLD)]
            # This composition bar is descriptive, not a separate calculation.
            segments = "".join(f'<div style="width:{v}%;background:{c};height:20px"></div>' for _, v, c in groups if v)
            legend = "".join(f'<span><i class="gb-swatch" style="background:{c}"></i>{n} <strong>{v}%</strong></span>' for n, v, c in groups)
            st.markdown('<div style="display:flex;overflow:hidden;border-radius:6px;background:#E3E9EF">' + segments + '</div>' + '<div class="gb-legend">' + legend + '</div>', unsafe_allow_html=True)
            st.caption("Open Portfolio Builder to adjust all five sleeves or change the regional small-cap split.")
    with right:
        with st.container(border=True):
            panel_heading("Reading the trade-off", "Comparison with the fixed-allocation Global 60/40 reference under the selected trading rules.")
            return_gap = (strategy["Annualized average return"] - benchmark["Annualized average return"]) * 100
            risk_gap = (strategy["Annualized volatility"] - benchmark["Annualized volatility"]) * 100
            dd_gap = (strategy["Maximum drawdown"] - benchmark["Maximum drawdown"]) * 100
            st.markdown(f"Average return difference: **{return_gap:+.2f} pp/year**  \nVolatility difference: **{risk_gap:+.2f} pp/year**  \nMaximum drawdown difference: **{dd_gap:+.2f} pp**")
            st.caption("A positive drawdown difference indicates a smaller peak-to-trough loss. Lower volatility is not a guarantee of capital preservation.")

with builder:
    with st.container(border=True):
        panel_heading("How weights evolve", "Actual post-trade portfolio weights, including the formation allocation. Weights drift between scheduled rebalances.")
        strategy_weights = result.runs[gb.STRATEGY]["weights_after"]
        initial = target.to_frame().T
        initial.index = pd.DatetimeIndex([wealth.index[0]])
        strategy_weights = pd.concat([initial, strategy_weights])
        fig = go.Figure()
        for ticker in target.index[target > 0]:
            fig.add_trace(go.Scatter(x=strategy_weights.index, y=strategy_weights[ticker],
                                     name=SHORT_NAMES[ticker], mode="lines", stackgroup="allocation",
                                     line=dict(color=ASSET_COLORS[ticker], width=0.6), fillcolor=ASSET_COLORS[ticker],
                                     hovertemplate="%{x|%b %Y}<br>%{y:.1%}<extra>%{fullData.name}</extra>"))
        style_chart(fig, height=355, ytitle="Portfolio weight", yformat=".0%")
        fig.update_yaxes(range=[0, 1])
        plot(fig, "allocation_history")
        st.caption("Buy and hold has no scheduled rebalances." if frequency == "Never" else f"{frequency} rebalancing resets the weights after the scheduled month-end return, except on the final observation.")
    with st.expander("Compare target allocations across portfolios"):
        allocation = result.weights[visible_portfolios].copy()
        allocation = allocation.loc[allocation.sum(axis=1) > 0]
        table = allocation.map(lambda value: f"{value:.1%}")
        table.insert(0, "Product", [gb.NAMES[ticker] for ticker in allocation.index])
        st.dataframe(table, width="stretch")
        st.caption("The Global 40/60 benchmark matches the reference equity sleeve. Changing the strategy weights may break that equivalence.")

with risk:
    st.subheader("Risk and return comparison")
    st.caption("Compare the six required assignment measures and month-end maximum drawdown. The same Global 60/40 reference is used even when hidden.")
    with st.container(border=True):
        panel_heading("Performance measures", "Calculated from aligned monthly net EUR returns. Percentage-point differences on Overview are not relative percentage changes.")
        formatted = metrics.copy().astype(object)
        for row in metrics.index:
            formatted.loc[row] = metrics.loc[row].map(lambda v: fmt(v, row in PERCENT_ROWS))
        st.dataframe(formatted, width="stretch")
        st.download_button("Download performance CSV", metrics.to_csv(index_label="Metric").encode("utf-8"),
                           file_name="global_golden_butterfly_performance.csv", mime="text/csv", key="download_metrics")
        st.caption("CSV stores unrounded numeric values; percentages are decimal fractions. N/A denotes an undefined ratio, e.g. the 60/40 information ratio against itself.")
    with st.container(border=True):
        panel_heading("Return versus risk", "Each point represents one portfolio. Higher return at lower volatility is preferable, all else equal.")
        plot(risk_return_chart(metrics, visible_portfolios), "risk_return_chart")
    with st.container(border=True):
        panel_heading("Drawdown history", "Decline from the previous month-end wealth peak. Recovery occurs when a portfolio returns to zero drawdown.")
        plot(line_chart(drawdown, visible_portfolios, "drawdown"), "drawdown_chart")
        st.caption("Intra-month losses are not captured and may be larger. No simulated retirement withdrawals are included.")
    with st.expander("How to interpret the measures"):
        definitions = [
            ("Annualized average return", "12 × mean monthly net return. Describes average annualized performance, not compounded growth."),
            ("Annualized volatility", "Monthly sample standard deviation × √12. Measures fluctuations, not every form of risk."),
            ("Sharpe ratio", "Annualized mean excess return divided by annualized excess-return volatility. Higher indicates more historical excess return per unit of risk."),
            ("Alpha (annualized)", "12 × monthly regression intercept of portfolio excess returns on Global 60/40 excess returns. Positive alpha is historical benchmark-adjusted return, not proof of skill."),
            ("Beta", "Monthly excess-return regression slope versus Global 60/40. A beta below one indicates lower historical sensitivity to that benchmark."),
            ("Information ratio", "Annualized average active return divided by annualized tracking error versus Global 60/40. Undefined for zero tracking error."),
            ("Maximum drawdown", "Largest month-end decline from a prior wealth peak; supplementary to the six required measures."),
        ]
        for label, definition in definitions:
            st.markdown(f"**{label}.** {definition}")

with methodology:
    st.subheader("Methodology and data")
    st.caption("Transparent assumptions, reproducible inputs and important investment limitations.")
    with st.container(border=True):
        panel_heading("Reference strategy and selected scenario")
        st.markdown("The reference portfolio is designed for moderately risk-tolerant European pre-retirement investors with a long investment horizon (approximately 10–25 years). It holds five equally weighted investment sleeves; VBR and DLS divide the small-cap sleeve equally. The strategy is long-only and fully invested.")
        assumptions = pd.DataFrame([
            ("Portfolio sleeves", "20 / 20 / 20 / 20 / 20%", " / ".join(map(str, sleeve_pct)) + "%"),
            ("US / international small caps", "50 / 50%", f"{us_pct} / {100-us_pct}%"),
            ("Starting capital", "EUR 1 normalized wealth series", f"{starting_capital:,.2f} EUR"),
            ("Rebalancing", gb.DEFAULT_REBALANCE, frequency),
            ("Trading cost", f"{gb.COST:.2%}", f"{transaction_cost:.2%}"),
            ("Return period", f"{months[0]:%b %Y} – {months[-1]:%b %Y}", f"{start_date:%b %Y} – {end_date:%b %Y}"),
            ("Base currency", "EUR", "EUR"),
            ("Regression / active-return reference", gb.BENCHMARK, gb.BENCHMARK),
        ], columns=["Assumption", "Notebook reference", "Selected scenario"])
        st.dataframe(assumptions, width="stretch", hide_index=True)
        st.markdown("**Trading implementation.** Fixed target weights are restored at the selected calendar month-end, after that month's return. Trading costs apply to gross purchases and sales. Initial formation, final liquidation, taxes, advisory fees and explicit FX conversion fees are excluded. Never means no rebalancing. Each selected window starts with fresh target weights; the wealth chart scales the normalized return path by the selected starting capital. No deposits or withdrawals are simulated.")
        st.markdown("**Data and risk-free rate.** Adjusted closing prices proxy reinvested distributions. Foreign-currency assets are translated into EUR without currency hedging. The previous month-end ECB deposit facility rate divided by 12 is the monthly EUR risk-free proxy.")
    with st.container(border=True):
        panel_heading("Validated data sources", "Actual instruments and exchange listings used by the shared data loader.")
        st.caption(f"Common return history: {months[0]:%b %Y} to {months[-1]:%b %Y}. Selected formation month-end: {wealth.index[0]:%d %b %Y}. Risk-free source: {data.risk_free_source}.")
        audit_columns = ["Product", "Role", "Yahoo ticker used", "Price source", "Trading currency", "FX source", "First close", "Last close", "Month-end observations"]
        st.dataframe(data.audit[audit_columns], width="stretch")
        st.caption("[Yahoo Finance](https://finance.yahoo.com/) · [ECB Data Portal](https://data.ecb.europa.eu/) · [FRED](https://fred.stlouisfed.org/)")
    with st.container(border=True):
        panel_heading("Risks and limitations")
        st.markdown("""
- Historical simulations are not forecasts. Equity, duration, inflation and currency risk remain, including simultaneous stock and bond declines.
- DLS is dividend-oriented rather than a pure international small-cap-value fund. VBR, DLS and US comparator funds may not be directly available to EU retail investors.
- The Global 60/40 benchmark uses equal long- and short-duration euro government bond sleeves, not a broad aggregate bond index. Both Golden Butterfly portfolios share the same gold ETC. The US comparison jointly changes geography, bond duration and currency exposure.
- The fixed fund universe was selected retrospectively. Surviving funds and historical data availability can introduce selection and survivorship bias. Scenario changes after seeing the results are sensitivity analysis, not an out-of-sample test.
- No missing prices are fabricated; the loader requires a complete common monthly history. Adjusted prices are total-return proxies, not official NAV returns. Market closing times and FX fixing times may differ.
        """)

st.markdown('<div class="gb-footer">Global Golden Butterfly · Financial Modeling / Group CH · Educational historical simulation, not investment advice.</div>', unsafe_allow_html=True)
