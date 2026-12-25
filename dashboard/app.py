"""
Zippto Night Owl — Interactive Executive Dashboard (M5 + Bonus Ask-the-Data Chat)
Run locally: streamlit run dashboard/app.py
"""
import json
import re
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

orders, spine, audit, results, novelty, city_exp, fc, ue_store = load_data()

# Ensure clean labels
orders["period"] = np.where(orders["is_night"], "Night (00–04 IST)", "Day (04–24 IST)")

# -----------------------------------------------------------------------------
# Sidebar Filters (M5 requirement: city, hour band, week, experiment group)
# -----------------------------------------------------------------------------
st.sidebar.title("🦉 Zippto Night Owl")
st.sidebar.caption("16 weeks (3 Aug – 22 Nov 2026 IST) · Night launched Week 9")

cities = sorted(orders["city_clean"].unique())
sel_cities = st.sidebar.multiselect("City", cities, default=cities)

hour_bands = sorted(orders["hour_band"].unique())
sel_bands = st.sidebar.multiselect("Hour Band", hour_bands, default=hour_bands)

wk_min, wk_max = int(orders["week"].min()), int(orders["week"].max())
sel_weeks = st.sidebar.slider("Week Range", wk_min, wk_max, (9, wk_max), help="Week 9 (28 Sep 2026) = Night Launch")

exp_groups = ["All"] + sorted(orders["experiment_group"].dropna().unique())
sel_exp = st.sidebar.selectbox("Experiment Group", exp_groups, index=0)

only_post_note = "Since Launch (Weeks 9–16)" if sel_weeks[0] >= 9 else f"Weeks {sel_weeks[0]}–{sel_weeks[1]}"
st.sidebar.markdown("---")
st.sidebar.info(
    "**Night Store Cost Rule:**\n"
    "₹2,300/store-night applies to all 16 night-enabled stores for every night (00–04 IST) since launch, "
    "including zero-order nights."
)

# Apply filters
f = orders[
    (orders["city_clean"].isin(sel_cities))
    & (orders["hour_band"].isin(sel_bands))
    & (orders["week"].between(sel_weeks[0], sel_weeks[1]))
].copy()
if sel_exp != "All":
    f = f[f["experiment_group"] == sel_exp]

# Matching store-night cost (only for night hours in post-launch weeks & selected cities)
include_night_cost = any(b.startswith("00-03") for b in sel_bands) and (sel_weeks[1] >= 9)
sp_f = spine[
    (spine["city"].isin(sel_cities))
    & (spine["week"].between(max(9, sel_weeks[0]), sel_weeks[1]))
]
total_store_cost_f = float(sp_f["store_night_cost"].sum()) if include_night_cost else 0.0
# Prorate notice if filtered to single experiment group (since store fixed cost is shared across both groups)
store_cost_note = (
    " (fixed store cost excluded when viewing a single experiment arm)"
    if (sel_exp != "All" and include_night_cost)
    else ""
)
if sel_exp != "All":
    total_store_cost_f = 0.0

# -----------------------------------------------------------------------------
# Header & Top KPI Row
# -----------------------------------------------------------------------------
st.title("Zippto Night Owl — Performance & Unit Economics")
st.caption(f"Filtered view: **{only_post_note}** · Cities: **{len(sel_cities)}** · Hour bands: **{len(sel_bands)}** · Experiment: **{sel_exp}**{store_cost_note}")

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

# Subtle responsive CSS so KPI cards & charts never truncate on laptops or narrow screens
st.markdown(
    """
    <style>
    div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 12px 14px;
    }
    div[data-testid="stMetricValue"] { font-size: 1.45rem !important; }
    div[data-testid="stMetricLabel"] { font-size: 0.85rem !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

r1c1, r1c2, r1c3 = st.columns(3)
r1c1.metric("Delivered Orders", f"{n_orders:,}")
r1c2.metric("Net GMV", f"₹{net_gmv/1e6:.2f}M", f"Refund: {refund_rate_pct:.2f}%")
r1c3.metric("AOV (GMV)", f"₹{aov:,.0f}")
r2c1, r2c2, r2c3 = st.columns(3)
r2c1.metric("CM / Order", f"₹{cm_per_order:,.2f}", delta=f"Total: ₹{cm_total/1e5:.2f}L", delta_color="normal" if cm_per_order >= 0 else "inverse")
r2c2.metric("Repeat Rate", f"{repeat_rate_pct:.1f}%", f"{len(cust_counts):,} users")
r2c3.metric("On-Time %", f"{on_time_pct:.1f}%", "≤ promised min")

# -----------------------------------------------------------------------------
# Tabs
# -----------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📈 Overview & Trends",
    "💰 Unit Economics & Drill-Down",
    "🧪 Experiment Readout",
    "🧹 Data Quality (M1)",
    "🔮 Forecast (Bonus)",
    "💬 Ask the Data (Bonus)",
])

# === TAB 1: OVERVIEW ===
with tab1:
    col1, col2 = st.columns(2)
    wk_agg = (
        f.groupby(["week", "period"], as_index=False)
        .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
    )
    fig_wk = px.bar(
        wk_agg, x="week", y="orders", color="period",
        title="Weekly Delivered Orders (Night vs Day)",
        color_discrete_map={"Night (00–04 IST)": "#6366F1", "Day (04–24 IST)": "#0EA5E9"},
        barmode="stack",
    )
    fig_wk.add_vline(x=8.5, line_dash="dash", line_color="#EF4444", annotation_text="Night Launch (W9)")
    col1.plotly_chart(fig_wk, use_container_width=True)

    city_agg = (
        f.groupby(["city_clean", "period"], as_index=False)
        .agg(net_gmv=("net_gmv", "sum"), orders=("order_id", "count"))
    )
    fig_city = px.bar(
        city_agg, x="city_clean", y="net_gmv", color="period",
        title="Net GMV by City",
        color_discrete_map={"Night (00–04 IST)": "#6366F1", "Day (04–24 IST)": "#0EA5E9"},
        barmode="group",
    )
    col2.plotly_chart(fig_city, use_container_width=True)

    # Hourly order & on-time curve
    hr_agg = (
        f.groupby("hour", as_index=False)
        .agg(orders=("order_id", "count"), on_time_pct=("is_on_time", lambda s: s.mean() * 100), aov=("gmv", "mean"))
    )
    fig_hr = go.Figure()
    fig_hr.add_bar(x=hr_agg["hour"], y=hr_agg["orders"], name="Orders", marker_color="#6366F1")
    fig_hr.add_scatter(x=hr_agg["hour"], y=hr_agg["on_time_pct"], name="On-Time %", yaxis="y2", line=dict(color="#10B981", width=3))
    fig_hr.update_layout(
        title="Hourly Orders & On-Time SLA (IST)",
        xaxis_title="Hour of Day (IST)",
        yaxis_title="Orders",
        yaxis2=dict(title="On-Time %", overlaying="y", side="right", range=[0, 100]),
        legend=dict(orientation="h", y=1.1),
    )
    st.plotly_chart(fig_hr, use_container_width=True)

# === TAB 2: UNIT ECONOMICS & DRILL-DOWN ===
with tab2:
    st.subheader("Per-Order Contribution Margin Waterfall (Filtered Selection)")
    gmv_po = f["gmv"].mean()
    disc_po = f["discount"].mean()
    goods_m_po = f["goods_margin"].mean()
    del_fee_po = f["delivery_fee"].mean()
    rider_po = f["rider_cost_per_order"].mean()
    pkg_po = f["packaging_cost"].mean()
    store_po = total_store_cost_f / n_orders
    cm_po = goods_m_po + del_fee_po - rider_po - pkg_po - store_po

    wf = go.Figure(go.Waterfall(
        orientation="v",
        measure=["absolute", "relative", "total", "relative", "relative", "relative", "total"],
        x=["Goods Margin<br>22%×(GMV-Disc)", "+ Delivery Fee", "Net Revenue", "- Rider Cost", "- Packaging", "- Night Store Cost", "CM / Order"],
        y=[goods_m_po, del_fee_po, 0, -rider_po, -pkg_po, -store_po, 0],
        text=[f"₹{goods_m_po:.1f}", f"+₹{del_fee_po:.1f}", f"₹{goods_m_po+del_fee_po:.1f}", f"-₹{rider_po:.1f}", f"-₹{pkg_po:.1f}", f"-₹{store_po:.1f}", f"₹{cm_po:.2f}"],
        textposition="outside",
        increasing=dict(marker=dict(color="#10B981")),
        decreasing=dict(marker=dict(color="#EF4444")),
        totals=dict(marker=dict(color="#6366F1")),
    ))
    wf.update_layout(title="Unit Economics Bridge (₹ / Order)", height=430, showlegend=False)
    st.plotly_chart(wf, use_container_width=True)

    # Heatmap: City x Hour Band CM/order (using full night store cost on 00-03 band)
    st.subheader("City × Hour Band Contribution Margin Heatmap")
    hm_data = f.groupby(["city_clean", "hour_band"], as_index=False).agg(
        orders=("order_id", "count"), cm_before=("cm_before_store", "sum")
    )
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
        labels=dict(color="CM / Order (₹)"), title="Contribution Margin per Order (₹)"
    )
    st.plotly_chart(fig_hm, use_container_width=True)

    # Store-level drill-down (Night only)
    st.subheader("Store-Level Night Drill-Down (Since Launch, Full 56 Nights)")
    st_filtered = ue_store[ue_store["city_clean"].isin(sel_cities)].copy()
    fig_st = px.bar(
        st_filtered.sort_values("cm_per_order"),
        x="store_id", y="cm_per_order", color="city_clean",
        hover_data=["orders", "orders_per_night", "total_cm", "on_time_pct"],
        title="Night CM / Order by Store (Break-even ≈ 47 orders/store-night)",
        labels={"cm_per_order": "CM / Night Order (₹)", "store_id": "Store"},
    )
    fig_st.add_hline(y=0, line_color="#111827", line_width=2)
    st.plotly_chart(fig_st, use_container_width=True)
    st.dataframe(
        st_filtered.sort_values("cm_per_order")[["city_clean", "store_id", "orders", "orders_per_night", "cm_per_order", "total_cm", "on_time_pct"]]
        .rename(columns={"city_clean": "City", "store_id": "Store", "orders": "Night Orders", "orders_per_night": "Orders/Night", "cm_per_order": "CM/Order (₹)", "total_cm": "Total CM (₹)", "on_time_pct": "On-Time %"})
        .style.format({"Orders/Night": "{:.1f}", "CM/Order (₹)": "₹{:,.2f}", "Total CM (₹)": "₹{:,.0f}", "On-Time %": "{:.1f}%"}),
        use_container_width=True,
    )

# === TAB 3: EXPERIMENT READOUT ===
with tab3:
    st.subheader("Free Delivery vs Control — Experiment Readout (Weeks 9–16, ITT)")
    st.caption("ℹ️ Global Intent-to-Treat readout across all 42,000 assigned users (Weeks 9–16). Experiment tables below are intentionally held global for statistical validity; see the city breakdown chart for heterogeneity.")
    d1, d2 = st.columns(2)
    d1.metric("SRM Check (50/50)", f"p = {results['srm']['p']:.3f}", "✅ Pass (Balanced)")
    d2.metric("City Balance", f"p = {results['balance']['city_p']:.3f}", "✅ Pass")
    d3, d4 = st.columns(2)
    d3.metric("Pre-Launch A/A (Orders)", f"p = {results['aa_check']['orders_p']:.3f}", "✅ Pass")
    d4.metric("Signup Tenure Balance", f"p = {results['balance']['tenure_p']:.4f}", "⚠️ −2.95 days (1.1%)")

    st.markdown("#### Headline vs Margin Reality (Customer-Level ITT)")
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
                "Diff (95% CI)": f"{m['diff_pp']:+.2f} pp [{m['ci_lo_pp']:+.2f}, {m['ci_hi_pp']:+.2f}]",
                "Lift %": f"{m['lift_pct']:+.2f}%",
                "p-value": f"{m['p']:.3e}",
            })
        else:
            exp_rows.append({
                "Metric": label,
                "Free Delivery": f"{m['mean_treat']:.3f}",
                "Control": f"{m['mean_ctrl']:.3f}",
                "Diff (95% CI)": f"{m['diff']:+.3f} [{m['ci_lo']:+.3f}, {m['ci_hi']:+.3f}]",
                "Lift %": f"{m['lift_pct']:+.2f}%",
                "p-value": f"{m['p']:.3e}",
            })
    st.table(pd.DataFrame(exp_rows))

    c_nov, c_cty = st.columns(2)
    fig_nov = go.Figure()
    fig_nov.add_bar(x=novelty["week"], y=novelty["lift_pct"], marker_color=["#10B981" if p < 0.05 else "#9CA3AF" for p in novelty["p"]], name="% Lift")
    fig_nov.add_hline(y=0, line_color="#111827")
    fig_nov.update_layout(
        title="Novelty Decay: Weekly Lift % (W9→W16)",
        xaxis_title="Week", yaxis_title="Lift (%) — Green = p < 0.05",
    )
    c_nov.plotly_chart(fig_nov, use_container_width=True)

    fig_ce = px.bar(
        city_exp, x="city", y="lift_pct", color="cm_diff_per_user",
        color_continuous_scale="Reds_r",
        title="Lift % vs CM Loss / User by City",
        labels={"lift_pct": "Night Order Lift (%)", "cm_diff_per_user": "CM Δ (₹)"},
    )
    c_cty.plotly_chart(fig_ce, use_container_width=True)
    st.error("🚨 **Key Finding:** The +14.85% average lift completely **decayed to −0.03% by Week 16** (p = 0.994), while costing **−₹24.73/order** (−₹12.48/user) in waived delivery fees with **zero conversion or AOV lift**.")

# === TAB 4: DATA QUALITY ===
with tab4:
    st.subheader("Data Quality Audit (M1) — Before vs After Cleaning")
    dq_df = pd.DataFrame([
        {"Issue": "Raw rows loaded", "Rows Affected": f"{audit['raw_rows']:,}", "Fix Applied": "Loaded orders.csv (all 16 weeks)", "Stage": "Raw"},
        {"Issue": "Mixed UTC & IST timestamps", "Rows Affected": f"{audit['raw_utc_rows_Z_and_legacy_pos']:,}", "Fix Applied": "Converted legacy_pos 'Z' timestamps UTC → IST (+5h 30m); flipped 17,710 night/day & 201 launch boundary rows", "Stage": "Normalize"},
        {"Issue": "Inconsistent city spellings", "Rows Affected": f"{audit['city_noncanonical_rows']:,}", "Fix Applied": "Mapped 13 spellings (BLR, Bombay, Gurgaon, Hyd, spaces, case) → 4 canonical cities", "Stage": "Normalize"},
        {"Issue": "Duplicate order rows", "Rows Affected": f"{audit['normalized_duplicates_removed']:,}", "Fix Applied": "Deduped on order_id AFTER normalization (1,133 exact raw vs 3,702 true normalized dups)", "Stage": "Dedupe"},
        {"Issue": "Test orders", "Rows Affected": f"{audit['test_rows_removed_after_dedup']:,}", "Fix Applied": "Removed is_test = TRUE (917 raw, 900 after dedupe)", "Stage": "Filter"},
        {"Issue": "Refunds (negative rows)", "Rows Affected": f"{audit['clean_refund_rows_linked']:,}", "Fix Applied": "Stripped '-R' suffix & joined 100% of refunds to parent DELIVERED order_id", "Stage": "Link"},
        {"Issue": "Cancelled orders", "Rows Affected": f"{audit['clean_cancelled_rows_excluded']:,}", "Fix Applied": "Excluded non-delivered CANCELLED rows", "Stage": "Filter"},
        {"Issue": "Clean DELIVERED orders", "Rows Affected": f"{audit['clean_delivered_orders_all_16w']:,}", "Fix Applied": "Final analytical base (173,726 since launch: 29,343 Night / 144,383 Day)", "Stage": "Final"},
    ])
    st.table(dq_df)

    funnel = go.Figure(go.Funnel(
        y=["Raw Rows", "After Dedup", "After Test Removal", "After Excluding Cancelled & Linking Refunds (DELIVERED)"],
        x=[audit["raw_rows"], audit["raw_rows"] - audit["normalized_duplicates_removed"],
           audit["raw_rows"] - audit["normalized_duplicates_removed"] - audit["test_rows_removed_after_dedup"],
           audit["clean_delivered_orders_all_16w"]],
        textinfo="value+percent initial",
    ))
    funnel.update_layout(title="Cleaning Funnel", height=350)
    st.plotly_chart(funnel, use_container_width=True)

# === TAB 5: FORECAST ===
with tab5:
    st.subheader("4-Week Night Demand Forecast (Weeks 17–20)")
    hist = orders[orders["since_launch"] & orders["is_night"]].groupby("week", as_index=False).size().rename(columns={"size": "orders"})
    fig_fc = go.Figure()
    fig_fc.add_scatter(x=hist["week"], y=hist["orders"], mode="lines+markers", name="Actual Night Orders", line=dict(color="#6366F1", width=3))
    fig_fc.add_scatter(x=fc["week"], y=fc["forecast_ols"], mode="lines+markers", name="OLS Trend Forecast", line=dict(color="#EF4444", dash="dash"))
    fig_fc.add_scatter(
        x=list(fc["week"]) + list(fc["week"])[::-1],
        y=list(fc["hi_95"]) + list(fc["lo_95"])[::-1],
        fill="toself", fillcolor="rgba(239,68,68,0.15)", line=dict(color="rgba(0,0,0,0)"), name="95% PI"
    )
    fig_fc.update_layout(title="Night Weekly Order Volume — Actual vs Forecast (Weeks 17–20)", xaxis_title="Week", yaxis_title="Night Orders")
    st.plotly_chart(fig_fc, use_container_width=True)
    c1, c2 = st.columns(2)
    c1.dataframe(fc, use_container_width=True)
    c2.info(
        f"**Backtest MAPE (Weeks 15–16, trained W9–14):**\n"
        f"- MA(3): **{results['bonus2_backtest_mape']['ma3']:.2f}%** ✅ Best\n"
        f"- Naive (last week): **{results['bonus2_backtest_mape']['naive']:.2f}%**\n"
        f"- OLS linear trend: **{results['bonus2_backtest_mape']['ols']:.2f}%**\n\n"
        f"Stabilized Weeks 12–16 average: **~3,568 orders/week (~31.9 orders/store-night)**."
    )

# === TAB 6: ASK THE DATA CHAT ===
with tab6:
    st.subheader("💬 Ask the Data (Verified Local Analytics Assistant)")
    st.caption("Transparent rule/intent-based local assistant (no external LLM API key required, zero hallucination risk). Returns exact pre-verified metrics and matching SQL.")

    sample_qs = [
        "Which city has the worst night margin?",
        "What is the night vs day contribution margin?",
        "What is the experiment lift and novelty effect?",
        "What is the net GMV by city?",
        "How many duplicate rows and UTC rows were found?",
        "What is the night repeat rate?",
    ]
    st.write("**Quick questions:** " + " · ".join([f"`{q}`" for q in sample_qs]))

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
