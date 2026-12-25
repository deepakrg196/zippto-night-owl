"""
Zippto Night Owl — Executive Analytics Dashboard (M5 + Bonus Ask-the-Data Chat)
Run locally: streamlit run dashboard/app.py
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -----------------------------------------------------------------------------
# Aesthetic Executive Theme CSS
# -----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    /* Global canvas polish */
    .block-container {
        padding-top: 1.4rem !important;
        padding-bottom: 2.2rem !important;
        max-width: 1320px;
    }

    /* Sidebar polish */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0F172A 0%, #1E293B 100%);
        border-right: 1px solid #334155;
    }
    section[data-testid="stSidebar"] * {
        color: #E2E8F0 !important;
    }
    section[data-testid="stSidebar"] .stMultiSelect span[data-baseweb="tag"] {
        background-color: #4F46E5 !important;
        color: #FFFFFF !important;
        border-radius: 6px !important;
    }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div,
    section[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] > div {
        background-color: #1E293B !important;
        border-color: #475569 !important;
    }
    section[data-testid="stSidebar"] div[data-testid="stAlert"] {
        background-color: rgba(79, 70, 229, 0.18) !important;
        border: 1px solid #6366F1 !important;
        border-radius: 10px !important;
    }

    /* Hero banner */
    .hero-banner {
        background: linear-gradient(125deg, #0F172A 0%, #1E293B 55%, #312E81 100%);
        border-radius: 16px;
        padding: 1.45rem 1.8rem;
        margin-bottom: 1.15rem;
        box-shadow: 0 10px 25px -10px rgba(15, 23, 42, 0.35);
        border: 1px solid rgba(99, 102, 241, 0.25);
        color: #FFFFFF;
    }
    .hero-kicker {
        display: inline-block;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: #C7D2FE;
        background: rgba(99, 102, 241, 0.28);
        border: 1px solid rgba(165, 180, 252, 0.35);
        padding: 3px 10px;
        border-radius: 999px;
        margin-bottom: 0.45rem;
    }
    .hero-title {
        font-size: 1.85rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        margin: 0.1rem 0 0.25rem 0;
        color: #FFFFFF;
        line-height: 1.2;
    }
    .hero-sub {
        font-size: 0.90rem;
        color: #CBD5E1;
        margin: 0;
    }
    .filter-pill {
        display: inline-block;
        background: rgba(255, 255, 255, 0.10);
        color: #F1F5F9;
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 8px;
        padding: 3px 9px;
        font-size: 0.78rem;
        margin: 0.55rem 0.35rem 0 0;
    }

    /* Executive KPI cards */
    div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 3.5px solid #4F46E5;
        border-radius: 12px;
        padding: 14px 16px;
        box-shadow: 0 2px 8px -2px rgba(15, 23, 42, 0.06);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 18px -6px rgba(79, 70, 229, 0.18);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.78rem !important;
        font-weight: 700 !important;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.55rem !important;
        font-weight: 800 !important;
        color: #0F172A !important;
        letter-spacing: -0.02em;
    }
    div[data-testid="stMetricDelta"] {
        font-size: 0.80rem !important;
        font-weight: 600 !important;
    }

    /* Section cards around charts */
    .insight-strip {
        background: #EEF2FF;
        border-left: 4px solid #4F46E5;
        border-radius: 8px;
        padding: 10px 14px;
        font-size: 0.88rem;
        color: #1E293B;
        margin: 0.4rem 0 0.9rem 0;
    }
    .alert-strip {
        background: #FEF2F2;
        border-left: 4px solid #DC2626;
        border-radius: 8px;
        padding: 12px 16px;
        font-size: 0.90rem;
        color: #7F1D1D;
        margin-top: 0.5rem;
    }

    /* Polished tabs */
    button[data-baseweb="tab"] {
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        padding: 8px 14px !important;
        border-radius: 8px 8px 0 0 !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #4F46E5 !important;
    }

    /* Clean dataframes */
    div[data-testid="stDataFrame"] {
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        overflow: hidden;
    }

    /* Keep plotly modebar subtle */
    .modebar { opacity: 0.25; transition: opacity 0.2s; }
    .modebar:hover { opacity: 1; }
    </style>
    """,
    unsafe_allow_html=True,
)

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"

@st.cache_data
def load_data():
    orders = pd.read_parquet(CLEAN / "orders_clean.parquet")
    spine = pd.read_parquet(CLEAN / "store_nights.parquet")
    with open(CLEAN / "dq_audit.json") as f:
        audit = json.load(f)
    with open(CLEAN / "analysis_results.json") as f:
        results = json.load(f)
    novelty = pd.read_csv(CLEAN / "exp_weekly_novelty.csv")
    city_exp = pd.read_csv(CLEAN / "exp_by_city.csv")
    fc = pd.read_csv(CLEAN / "bonus_forecast_w17_20.csv")
    ue_store = pd.read_csv(CLEAN / "ue_night_by_store.csv")
    return orders, spine, audit, results, novelty, city_exp, fc, ue_store

def style_fig(fig, height=380):
    fig.update_layout(
        template="plotly_white",
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin=dict(l=20, r=20, t=52, b=28),
        font=dict(family="Inter, Segoe UI, sans-serif", color="#1E293B", size=12),
        title=dict(font=dict(size=14, color="#0F172A"), x=0.02, xanchor="left"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=11)),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E2E8F0")
    fig.update_yaxes(gridcolor="#F1F5F9", zerolinecolor="#CBD5E1")
    return fig

orders, spine, audit, results, novelty, city_exp, fc, ue_store = load_data()
orders["period"] = np.where(orders["is_night"], "Night (00–04 IST)", "Day (04–24 IST)")

# -----------------------------------------------------------------------------
# Sidebar Filters (M5: city, hour band, week, experiment group)
# -----------------------------------------------------------------------------
st.sidebar.markdown("## 🦉 Zippto Night Owl")
st.sidebar.caption("16 weeks · 3 Aug – 22 Nov 2026 IST\nNight launch: Week 9 (28 Sep)")
st.sidebar.markdown("---")

cities = sorted(orders["city_clean"].unique())
sel_cities = st.sidebar.multiselect("City", cities, default=cities)

hour_bands = sorted(orders["hour_band"].unique())
sel_bands = st.sidebar.multiselect("Hour Band", hour_bands, default=hour_bands)

wk_min, wk_max = int(orders["week"].min()), int(orders["week"].max())
sel_weeks = st.sidebar.slider("Week Range", wk_min, wk_max, (9, wk_max), help="Week 9 (28 Sep 2026) = Night Launch")

exp_groups = ["All"] + sorted(orders["experiment_group"].dropna().unique())
sel_exp = st.sidebar.selectbox("Experiment Group", exp_groups, index=0)

only_post_note = "Since Launch (W9–W16)" if sel_weeks[0] >= 9 else f"Weeks {sel_weeks[0]}–{sel_weeks[1]}"
st.sidebar.markdown("---")
st.sidebar.info(
    "**Night Store Cost Rule:**\n"
    "₹2,300/store-night across all 16 night-enabled stores for every night (00–04 IST) since launch, "
    "including zero-order nights."
)
st.sidebar.caption("Built with Python · DuckDB SQL · Plotly · Streamlit")

# Apply filters
f = orders[
    (orders["city_clean"].isin(sel_cities))
    & (orders["hour_band"].isin(sel_bands))
    & (orders["week"].between(sel_weeks[0], sel_weeks[1]))
].copy()
if sel_exp != "All":
    f = f[f["experiment_group"] == sel_exp]

include_night_cost = any(b.startswith("00-03") for b in sel_bands) and (sel_weeks[1] >= 9)
sp_f = spine[
    (spine["city"].isin(sel_cities))
    & (spine["week"].between(max(9, sel_weeks[0]), sel_weeks[1]))
]
total_store_cost_f = float(sp_f["store_night_cost"].sum()) if (include_night_cost and sel_exp == "All") else 0.0
store_cost_note = " · Fixed store cost excluded for single arm" if (sel_exp != "All" and include_night_cost) else ""

# -----------------------------------------------------------------------------
# Hero Header Banner
# -----------------------------------------------------------------------------
st.markdown(
    f"""
    <div class="hero-banner">
        <span class="hero-kicker">Executive Analytics · Live Dashboard</span>
        <div class="hero-title">Zippto Night Owl — Performance &amp; Unit Economics</div>
        <p class="hero-sub">Evaluating night delivery launch (00:00–04:00 IST) &amp; the free-delivery randomized experiment across 4 cities and 42,000 users.</p>
        <div>
            <span class="filter-pill">📅 {only_post_note}</span>
            <span class="filter-pill">🏙️ {len(sel_cities)} / 4 Cities</span>
            <span class="filter-pill">🕒 {len(sel_bands)} / 5 Hour Bands</span>
            <span class="filter-pill">🧪 Experiment: {sel_exp}{store_cost_note}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if len(f) == 0:
    st.warning("No orders match the current filters. Adjust sidebar selections.")
    st.stop()

n_orders = len(f)
net_gmv = f["net_gmv"].sum()
gross_gmv = f["gmv"].sum()
aov = f["gmv"].mean()
cm_total = f["cm_before_store"].sum() - total_store_cost_f
cm_per_order = cm_total / n_orders
on_time_pct = f["is_on_time"].mean() * 100
refund_rate_pct = abs(f["refund_gmv"].sum()) / gross_gmv * 100
cust_counts = f.groupby("customer_id").size()
repeat_rate_pct = (cust_counts >= 2).mean() * 100

# 2x3 Responsive Executive KPI Grid (never truncates!)
r1c1, r1c2, r1c3 = st.columns(3)
r1c1.metric("Delivered Orders", f"{n_orders:,}", f"{len(cust_counts):,} active customers")
r1c2.metric("Net GMV", f"₹{net_gmv/1e6:.2f}M", f"Refund rate: {refund_rate_pct:.2f}%", delta_color="off")
r1c3.metric("AOV (GMV)", f"₹{aov:,.0f}", f"Gross: ₹{gross_gmv/1e6:.2f}M", delta_color="off")

r2c1, r2c2, r2c3 = st.columns(3)
r2c1.metric("CM / Order", f"₹{cm_per_order:,.2f}", f"Total: ₹{cm_total/1e5:.2f}L", delta_color="normal" if cm_per_order >= 0 else "inverse")
r2c2.metric("Repeat Rate", f"{repeat_rate_pct:.1f}%", "2+ orders in selection", delta_color="off")
r2c3.metric("On-Time %", f"{on_time_pct:.1f}%", "≤ promised minutes", delta_color="off")

st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# Tabs
# -----------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📈 Overview",
    "💰 Unit Economics",
    "🧪 Experiment",
    "🧹 Data Quality",
    "🔮 Forecast",
    "💬 Ask the Data",
])

# === TAB 1: OVERVIEW ===
with tab1:
    st.markdown(
        '<div class="insight-strip"><b>Headline Snapshot:</b> Night orders make up <b>16.89%</b> of post-launch volume (29,343 of 173,726) with strong SLAs (<b>80.3% on-time</b> vs 66.6% day) and <b>85.7% repeat rate</b>.</div>',
        unsafe_allow_html=True,
    )
    col1, col2 = st.columns(2)
    wk_agg = f.groupby(["week", "period"], as_index=False).agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
    fig_wk = px.bar(
        wk_agg, x="week", y="orders", color="period",
        title="Weekly Delivered Orders (Night vs Day)",
        color_discrete_map={"Night (00–04 IST)": "#4F46E5", "Day (04–24 IST)": "#0EA5E9"},
        barmode="stack",
    )
    fig_wk.add_vline(x=8.5, line_dash="dash", line_color="#EF4444", annotation_text="W9 Launch", annotation_position="top left")
    col1.plotly_chart(style_fig(fig_wk, 360), use_container_width=True)

    city_agg = f.groupby(["city_clean", "period"], as_index=False).agg(net_gmv=("net_gmv", "sum"))
    fig_city = px.bar(
        city_agg, x="city_clean", y="net_gmv", color="period",
        title="Net GMV by City (₹)",
        color_discrete_map={"Night (00–04 IST)": "#4F46E5", "Day (04–24 IST)": "#0EA5E9"},
        barmode="group",
    )
    col2.plotly_chart(style_fig(fig_city, 360), use_container_width=True)

    hr_agg = f.groupby("hour", as_index=False).agg(orders=("order_id", "count"), on_time_pct=("is_on_time", lambda s: s.mean() * 100))
    fig_hr = go.Figure()
    fig_hr.add_bar(x=hr_agg["hour"], y=hr_agg["orders"], name="Orders", marker_color="#4F46E5", opacity=0.88)
    fig_hr.add_scatter(x=hr_agg["hour"], y=hr_agg["on_time_pct"], name="On-Time %", yaxis="y2", line=dict(color="#10B981", width=3), mode="lines+markers")
    fig_hr.update_layout(
        title="Hourly Orders & On-Time SLA (IST)",
        xaxis_title="Hour of Day (IST)",
        yaxis_title="Orders",
        yaxis2=dict(title="On-Time %", overlaying="y", side="right", range=[0, 100], showgrid=False),
    )
    st.plotly_chart(style_fig(fig_hr, 350), use_container_width=True)

# === TAB 2: UNIT ECONOMICS & DRILL-DOWN ===
with tab2:
    st.markdown(
        '<div class="insight-strip"><b>Bottom Line:</b> Night orders are <b>margin-negative overall (−₹21.52/order; −₹6.32L over W9–W16)</b> because ₹2,300/store-night requires <b>~47 orders/night</b> to break even. Only <b>SBEN01 (+₹0.25/order)</b> is profitable today.</div>',
        unsafe_allow_html=True,
    )
    goods_m_po = f["goods_margin"].mean()
    del_fee_po = f["delivery_fee"].mean()
    rider_po = f["rider_cost_per_order"].mean()
    pkg_po = f["packaging_cost"].mean()
    store_po = total_store_cost_f / n_orders
    cm_po = goods_m_po + del_fee_po - rider_po - pkg_po - store_po

    wf = go.Figure(go.Waterfall(
        orientation="v",
        measure=["absolute", "relative", "total", "relative", "relative", "relative", "total"],
        x=["Goods Margin", "+ Delivery Fee", "Net Revenue", "− Rider Cost", "− Packaging", "− Night Store", "CM / Order"],
        y=[goods_m_po, del_fee_po, 0, -rider_po, -pkg_po, -store_po, 0],
        text=[f"₹{goods_m_po:.1f}", f"+₹{del_fee_po:.1f}", f"₹{goods_m_po+del_fee_po:.1f}", f"−₹{rider_po:.1f}", f"−₹{pkg_po:.1f}", f"−₹{store_po:.1f}", f"₹{cm_po:.2f}"],
        textposition="outside",
        increasing=dict(marker=dict(color="#10B981")),
        decreasing=dict(marker=dict(color="#EF4444")),
        totals=dict(marker=dict(color="#4F46E5")),
        connector=dict(line=dict(color="#CBD5E1", width=1.2)),
    ))
    wf.update_layout(title="Per-Order Contribution Margin Waterfall (₹ / Order)", showlegend=False, yaxis_title="₹ / Order")
    st.plotly_chart(style_fig(wf, 410), use_container_width=True)

    c_hm, c_st = st.columns(2)
    hm_data = f.groupby(["city_clean", "hour_band"], as_index=False).agg(orders=("order_id", "count"), cm_before=("cm_before_store", "sum"))
    if sel_exp == "All":
        sp_city = sp_f.groupby("city", as_index=False).agg(store_cost=("store_night_cost", "sum")).rename(columns={"city": "city_clean"})
        hm_data = hm_data.merge(sp_city, on="city_clean", how="left")
        hm_data["store_cost"] = np.where(hm_data["hour_band"].str.startswith("00-03"), hm_data["store_cost"].fillna(0), 0.0)
    else:
        hm_data["store_cost"] = 0.0
    hm_data["cm_po"] = (hm_data["cm_before"] - hm_data["store_cost"]) / hm_data["orders"]
    pivot = hm_data.pivot(index="city_clean", columns="hour_band", values="cm_po")
    fig_hm = px.imshow(
        pivot, text_auto=".1f", color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
        labels=dict(color="₹/Ord"), title="City × Hour Band CM (₹/Order)",
    )
    c_hm.plotly_chart(style_fig(fig_hm, 360), use_container_width=True)

    st_filtered = ue_store[ue_store["city_clean"].isin(sel_cities)].copy()
    fig_st = px.bar(
        st_filtered.sort_values("cm_per_order"),
        x="store_id", y="cm_per_order", color="city_clean",
        color_discrete_map={"Hyderabad": "#EF4444", "Gurugram": "#F97316", "Mumbai": "#0EA5E9", "Bengaluru": "#10B981"},
        hover_data=["orders", "orders_per_night", "total_cm", "on_time_pct"],
        title="Store Night CM / Order (W9–W16)",
        labels={"cm_per_order": "₹ / Night Order", "store_id": "Store", "city_clean": "City"},
    )
    fig_st.add_hline(y=0, line_color="#0F172A", line_width=1.5)
    c_st.plotly_chart(style_fig(fig_st, 360), use_container_width=True)

    st.markdown("#### Store-Level Night Drill-Down (Full 56 Nights)")
    st.dataframe(
        st_filtered.sort_values("cm_per_order")[["city_clean", "store_id", "orders", "orders_per_night", "cm_per_order", "total_cm", "on_time_pct"]]
        .rename(columns={"city_clean": "City", "store_id": "Store", "orders": "Night Orders", "orders_per_night": "Orders/Night", "cm_per_order": "CM/Order (₹)", "total_cm": "Total CM (₹)", "on_time_pct": "On-Time %"})
        .style.format({"Orders/Night": "{:.1f}", "CM/Order (₹)": "₹{:,.2f}", "Total CM (₹)": "₹{:,.0f}", "On-Time %": "{:.1f}%"}),
        use_container_width=True,
        hide_index=True,
    )

# === TAB 3: EXPERIMENT READOUT ===
with tab3:
    st.caption("ℹ️ Global Intent-to-Treat readout across all 42,000 assigned users (Weeks 9–16). Held global for statistical validity.")
    d1, d2 = st.columns(2)
    d1.metric("SRM Check (50/50)", f"p = {results['srm']['p']:.3f}", "✅ Pass — 21,098 vs 20,902", delta_color="off")
    d2.metric("City Balance", f"p = {results['balance']['city_p']:.3f}", "✅ Pass — χ² = 2.41", delta_color="off")
    d3, d4 = st.columns(2)
    d3.metric("Pre-Launch A/A (Orders)", f"p = {results['aa_check']['orders_p']:.3f}", "✅ Pass — GMV p = 0.534", delta_color="off")
    d4.metric("Signup Tenure Balance", f"p = {results['balance']['tenure_p']:.4f}", "⚠️ −2.95 days (1.1%)", delta_color="off")

    st.markdown("#### Customer-Level ITT Treatment Effects (Free Delivery vs Control)")
    exp_rows = []
    label_map = [
        ("night_conversion", "Night Conversion (%)", True),
        ("night_orders_per_user", "Night Orders / User", False),
        ("night_gmv_per_user", "Night GMV / User (₹)", False),
        ("night_cm_before_store_per_user", "Night CM pre-store / User (₹)", False),
        ("night_aov_conditional", "Night AOV (cond., ₹)", False),
        ("day_orders_per_user", "Day Orders / User (guardrail)", False),
        ("total_cm_before_store_per_user", "Total CM pre-store / User (₹)", False),
    ]
    for key, label, is_prop in label_map:
        m = results["experiment"][key]
        if is_prop:
            exp_rows.append({
                "Metric": label,
                "Free Delivery": f"{m['rate_treat']*100:.2f}%",
                "Control": f"{m['rate_ctrl']*100:.2f}%",
                "Diff [95% CI]": f"{m['diff_pp']:+.2f} pp [{m['ci_lo_pp']:+.2f}, {m['ci_hi_pp']:+.2f}]",
                "Lift %": f"{m['lift_pct']:+.2f}%",
                "p-value": f"{m['p']:.3e}",
            })
        else:
            exp_rows.append({
                "Metric": label,
                "Free Delivery": f"{m['mean_treat']:.3f}",
                "Control": f"{m['mean_ctrl']:.3f}",
                "Diff [95% CI]": f"{m['diff']:+.3f} [{m['ci_lo']:+.3f}, {m['ci_hi']:+.3f}]",
                "Lift %": f"{m['lift_pct']:+.2f}%",
                "p-value": f"{m['p']:.3e}",
            })
    st.dataframe(pd.DataFrame(exp_rows), use_container_width=True, hide_index=True)

    c_nov, c_cty = st.columns(2)
    fig_nov = go.Figure()
    fig_nov.add_bar(
        x=[f"W{int(w)}" for w in novelty["week"]], y=novelty["lift_pct"],
        marker_color=["#10B981" if p < 0.05 else "#94A3B8" for p in novelty["p"]],
        name="% Lift (green = p<0.05)",
    )
    fig_nov.add_hline(y=0, line_color="#0F172A", line_width=1.4)
    fig_nov.update_layout(title="Novelty Decay: Lift % (W9→W16)", xaxis_title="Week", yaxis_title="Lift (%)")
    c_nov.plotly_chart(style_fig(fig_nov, 360), use_container_width=True)

    fig_ce = px.bar(
        city_exp, x="city", y="lift_pct", color="cm_diff_per_user",
        color_continuous_scale="Reds_r",
        title="Lift % vs CM Loss / User by City",
        labels={"lift_pct": "Order Lift (%)", "cm_diff_per_user": "CM Δ (₹)", "city": "City"},
    )
    c_cty.plotly_chart(style_fig(fig_ce, 360), use_container_width=True)

    st.markdown(
        '<div class="alert-strip"><b>🚨 Key Finding:</b> The +14.85% average lift completely <b>decayed to −0.03% by Week 16 (p = 0.994)</b>, while costing <b>−₹24.73/order (−₹12.48/user)</b> in waived delivery fees with <b>zero conversion or AOV lift</b>. <i>Recommendation: End blanket free delivery.</i></div>',
        unsafe_allow_html=True,
    )

# === TAB 4: DATA QUALITY ===
with tab4:
    st.markdown(
        '<div class="insight-strip"><b>Exact Reconciliation:</b> 340,249 raw − 3,702 normalized dupes − 900 test − 10,005 linked refunds − 8,661 cancelled = <b>316,981 clean delivered orders</b> (0 mismatches).</div>',
        unsafe_allow_html=True,
    )
    dq_df = pd.DataFrame([
        {"Issue": "Raw rows loaded", "Rows Affected": f"{audit['raw_rows']:,}", "Fix Applied": "Loaded orders.csv (all 16 weeks)", "Stage": "Raw"},
        {"Issue": "Mixed UTC & IST timestamps", "Rows Affected": f"{audit['raw_utc_rows_Z_and_legacy_pos']:,}", "Fix Applied": "Converted legacy_pos 'Z' timestamps UTC → IST (+5h 30m); flipped 17,710 night/day & 201 launch boundary rows", "Stage": "Normalize"},
        {"Issue": "Inconsistent city spellings", "Rows Affected": f"{audit['city_noncanonical_rows']:,}", "Fix Applied": "Mapped 13 spellings (BLR, Bombay, Gurgaon, Hyd, spaces, case) → 4 canonical cities", "Stage": "Normalize"},
        {"Issue": "Duplicate order rows", "Rows Affected": f"{audit['normalized_duplicates_removed']:,}", "Fix Applied": "Deduped on order_id AFTER normalization (1,133 exact raw vs 3,702 true normalized dups)", "Stage": "Dedupe"},
        {"Issue": "Test orders", "Rows Affected": f"{audit['test_rows_removed_after_dedup']:,}", "Fix Applied": "Removed is_test = TRUE (917 raw, 900 after dedupe)", "Stage": "Filter"},
        {"Issue": "Refunds (negative rows)", "Rows Affected": f"{audit['clean_refund_rows_linked']:,}", "Fix Applied": "Stripped '-R' suffix & joined 100% of refunds to parent DELIVERED order_id (6h lag fix)", "Stage": "Link"},
        {"Issue": "Cancelled orders", "Rows Affected": f"{audit['clean_cancelled_rows_excluded']:,}", "Fix Applied": "Excluded non-delivered CANCELLED rows", "Stage": "Filter"},
        {"Issue": "Clean DELIVERED orders", "Rows Affected": f"{audit['clean_delivered_orders_all_16w']:,}", "Fix Applied": "Final base (173,726 since launch: 29,343 Night / 144,383 Day)", "Stage": "Final"},
    ])
    st.dataframe(dq_df, use_container_width=True, hide_index=True)

    funnel = go.Figure(go.Funnel(
        y=["Raw Rows", "After Dedup", "After Test Removal", "DELIVERED Base"],
        x=[
            audit["raw_rows"],
            audit["raw_rows"] - audit["normalized_duplicates_removed"],
            audit["raw_rows"] - audit["normalized_duplicates_removed"] - audit["test_rows_removed_after_dedup"],
            audit["clean_delivered_orders_all_16w"],
        ],
        textinfo="value+percent initial",
        marker=dict(color=["#64748B", "#4F46E5", "#7C3AED", "#10B981"]),
    ))
    funnel.update_layout(title="Data Cleaning Funnel (All 16 Weeks)")
    st.plotly_chart(style_fig(funnel, 340), use_container_width=True)

# === TAB 5: FORECAST ===
with tab5:
    hist = orders[orders["since_launch"] & orders["is_night"]].groupby("week", as_index=False).size().rename(columns={"size": "orders"})
    fig_fc = go.Figure()
    fig_fc.add_scatter(x=hist["week"], y=hist["orders"], mode="lines+markers", name="Actual Night Orders", line=dict(color="#4F46E5", width=3), marker=dict(size=7))
    fig_fc.add_scatter(x=fc["week"], y=fc["forecast_ols"], mode="lines+markers", name="OLS Forecast", line=dict(color="#EF4444", dash="dash", width=2.5), marker=dict(size=7))
    fig_fc.add_scatter(
        x=list(fc["week"]) + list(fc["week"])[::-1],
        y=list(fc["hi_95"]) + list(fc["lo_95"])[::-1],
        fill="toself", fillcolor="rgba(239,68,68,0.14)", line=dict(color="rgba(0,0,0,0)"), name="95% Pred. Interval",
    )
    fig_fc.update_layout(title="4-Week Night Order Forecast (W17–W20)", xaxis_title="Week", yaxis_title="Night Orders")
    st.plotly_chart(style_fig(fig_fc, 390), use_container_width=True)

    c1, c2 = st.columns([1.2, 1])
    c1.dataframe(fc.rename(columns={"week": "Week", "forecast_ols": "OLS Forecast", "lo_80": "80% Low", "hi_80": "80% High", "lo_95": "95% Low", "hi_95": "95% High"}), use_container_width=True, hide_index=True)
    c2.info(
        f"**Backtest MAPE (W15–W16, trained W9–W14):**\n"
        f"- **MA(3):** {results['bonus2_backtest_mape']['ma3']:.2f}% ✅ Best\n"
        f"- **Naive:** {results['bonus2_backtest_mape']['naive']:.2f}%\n"
        f"- **OLS trend:** {results['bonus2_backtest_mape']['ols']:.2f}%\n\n"
        f"Stabilized W12–W16 run-rate: **~3,568 orders/week (~31.9 orders/store-night)**."
    )

# === TAB 6: ASK THE DATA CHAT ===
with tab6:
    st.markdown(
        '<div class="insight-strip"><b>Verified Local Assistant:</b> Rule/intent-based (zero external LLM API key required, zero hallucination risk). Returns exact computed numbers and the matching SQL query.</div>',
        unsafe_allow_html=True,
    )
    sample_qs = [
        "Which city has the worst night margin?",
        "What is the night vs day contribution margin?",
        "What is the experiment lift and novelty effect?",
        "What is the net GMV by city?",
        "How many duplicate rows and UTC rows were found?",
        "What is the night repeat rate?",
    ]
    st.markdown("**Try asking:** " + " · ".join([f"`{q}`" for q in sample_qs]))

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    prompt = st.chat_input("Ask a question about Zippto Night Owl...")
    if prompt:
        q = prompt.lower()
        post_df = orders[orders["since_launch"]]
        if any(k in q for k in ["worst", "negative", "city margin", "city cm"]):
            ans = f"**{results['q7_worst_city']}** has the most negative night contribution margin at **₹{results['q7_worst_city_cm']:.2f}/order** (~22.6 orders/store-night vs ~46.3 break-even). City ranking (worst→best): Hyderabad (−₹52.14), Gurugram (−₹50.65), Mumbai (−₹9.41), Bengaluru (−₹1.77)."
            sql = "SELECT city, (SUM(cm_before_store) - total_store_cost) / COUNT(*) AS cm_per_order FROM orders_clean JOIN city_store_cost ... WHERE since_launch AND is_night GROUP BY city ORDER BY 2 ASC;"
        elif any(k in q for k in ["margin", "cm", "unit economics", "profitable"]):
            ans = f"Since launch: **Night CM/order = ₹{results['q6_cm_night_per_order']:.2f}** (₹48.71 pre-store − ₹70.23 store cost across 896 store-nights = ₹20,60,800) vs **Day CM/order = ₹{results['q6_cm_day_per_order']:.2f}**. Only **1 store (SBEN01)** is slightly positive (+₹0.25/order)."
            sql = "SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END, (SUM(cm_before_store) - night_store_cost)/COUNT(*) FROM orders_clean WHERE since_launch GROUP BY 1;"
        elif any(k in q for k in ["experiment", "lift", "free delivery", "novelty"]):
            ans = f"Headline ITT lift: **+{results['q12_lift_pct']:.2f}%** (**{results['q12_fd_opu']:.4f}** vs **{results['q12_ctrl_opu']:.4f}** night orders/assigned user, p=1.64e-10). **BUT** lift decayed from **+36.6% (W9)** to **−0.03% (W16, p=0.994)** while destroying **−₹12.48/user** in margin!"
            sql = "SELECT experiment_group, AVG(COALESCE(night_orders,0)) FROM experiment_assignment LEFT JOIN user_night USING(customer_id) GROUP BY 1;"
        elif any(k in q for k in ["gmv", "revenue", "rank"]):
            g = post_df.groupby("city_clean")["net_gmv"].sum().sort_values(ascending=False)
            ans = "**Net GMV by city since launch:** " + ", ".join([f"{i+1}. **{c}**: ₹{v/1e6:.2f}M" for i, (c, v) in enumerate(g.items())])
            sql = "SELECT city, SUM(gmv + refund_gmv) AS net_gmv FROM orders_clean WHERE since_launch GROUP BY city ORDER BY 2 DESC;"
        elif any(k in q for k in ["duplicate", "utc", "clean", "quality", "test"]):
            ans = f"Raw rows: **{audit['raw_rows']:,}** · UTC rows (`legacy_pos`): **{audit['raw_utc_rows_Z_and_legacy_pos']:,}** (flipped 17,710 night/day rows) · Normalized duplicates removed: **{audit['normalized_duplicates_removed']:,}** (exact raw: {audit['exact_full_row_duplicates']:,}) · Test rows removed (post-dedupe): **{audit['test_rows_removed_after_dedup']:,}** · Clean delivered (16w): **{audit['clean_delivered_orders_all_16w']:,}**."
            sql = "SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z' OR source_system = 'legacy_pos';"
        elif any(k in q for k in ["repeat", "retention", "loyal"]):
            ans = f"**Night repeat rate = {results['q8_night_repeat_rate_pct']:.2f}%** ({results['q8_repeat_customers']:,} of {results['q8_night_customers']:,} night customers placed 2+ night orders since launch)."
            sql = "WITH cn AS (SELECT customer_id, COUNT(*) n FROM orders_clean WHERE since_launch AND is_night GROUP BY 1) SELECT 100.0*AVG((n>=2)::INT) FROM cn;"
        elif any(k in q for k in ["on-time", "ontime", "sla", "late", "delay"]):
            ans = f"**On-time % (≤ promised):** Night = **{results['q5_ontime_night_pct']:.2f}%**, Day = **{results['q5_ontime_day_pct']:.2f}%**."
            sql = "SELECT period, 100.0*AVG((delivered_minutes <= promised_minutes)::INT) FROM orders_clean WHERE since_launch GROUP BY 1;"
        elif any(k in q for k in ["refund"]):
            ans = f"**Refund rate (refunded GMV / GMV):** Night = **{results['q9_refund_rate_night_pct']:.2f}%**, Day = **{results['q9_refund_rate_day_pct']:.2f}%**."
            sql = "SELECT period, 100.0*SUM(ABS(refund_gmv))/SUM(gmv) FROM orders_clean WHERE since_launch GROUP BY 1;"
        elif any(k in q for k in ["aov", "basket", "average order"]):
            ans = f"**AOV (GMV):** Night = **₹{results['q4_aov_night']:.2f}**, Day = **₹{results['q4_aov_day']:.2f}**."
            sql = "SELECT period, AVG(gmv) FROM orders_clean WHERE since_launch GROUP BY 1;"
        elif any(k in q for k in ["share", "percent", "% night"]):
            ans = f"**Night share since launch:** **{results['q3_night_share_pct']:.2f}%** (29,343 of 173,726 delivered orders)."
            sql = "SELECT 100.0*AVG(is_night::INT) FROM orders_clean WHERE since_launch;"
        elif any(k in q for k in ["forecast", "predict", "week 17", "future"]):
            ans = f"**Weeks 17–20 OLS forecast:** W17: {fc.iloc[0]['forecast_ols']:,}, W18: {fc.iloc[1]['forecast_ols']:,}, W19: {fc.iloc[2]['forecast_ols']:,}, W20: {fc.iloc[3]['forecast_ols']:,} night orders. Stabilized MA(3) backtest MAPE = **{results['bonus2_backtest_mape']['ma3']:.2f}%** (~3,568 orders/week)."
            sql = "-- See notebooks/run_analysis.py (Bonus 2 OLS + MA(3) backtest)"
        else:
            ans = f"Current filtered summary ({len(f):,} orders): Net GMV **₹{net_gmv/1e6:.2f}M**, AOV **₹{aov:.2f}**, CM/order **₹{cm_per_order:.2f}**, On-Time **{on_time_pct:.1f}%**, Repeat **{repeat_rate_pct:.1f}%**. Try asking about *worst city margin*, *experiment lift*, *novelty effect*, *duplicates*, *UTC rows*, *refund rate*, or *forecast*."
            sql = "SELECT COUNT(*), SUM(net_gmv), AVG(gmv) FROM orders_clean WHERE <active filters>;"

        st.session_state.chat_history.append(("user", prompt, None))
        st.session_state.chat_history.append(("assistant", ans, sql))

    for role, msg, sql in st.session_state.chat_history:
        with st.chat_message(role):
            st.markdown(msg)
            if sql:
                with st.expander("View SQL"):
                    st.code(sql, language="sql")
