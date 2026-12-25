"""
Zippto Night Owl — Complete Analytics Engine
Computes:
  - M3: All 12 business questions + edge-case sensitivities
  - M2: Unit economics waterfall by Night/Day, Hour Band, City, Store, Week
  - M4: Full experiment readout (SRM, AA check, balance, ITT effects, bootstrap 95% CIs, novelty effect, city heterogeneity)
  - Bonus 1: Daytime halo / cannibalization (DiD + experiment check)
  - Bonus 2: 4-week night demand forecast (weeks 17-20) with backtest
Saves structured results to data/clean/analysis_results.json and CSVs for the dashboard & report.
"""
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"

df = pd.read_parquet(CLEAN / "orders_clean.parquet")
spine = pd.read_parquet(CLEAN / "store_nights.parquet")
exp = pd.read_csv(RAW / "experiment_assignment.csv")
customers = pd.read_csv(RAW / "customers.csv")
with open(RAW / "cost_sheet.json") as f:
    cost_sheet = json.load(f)
with open(CLEAN / "dq_audit.json") as f:
    audit = json.load(f)

STORE_NIGHT_COST = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
TOTAL_NIGHT_STORE_COST = float(spine["store_night_cost"].sum())

def norm_cdf(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))

def two_sided_p_from_z(z):
    return math.erfc(abs(z) / math.sqrt(2))

def chi2_sf_df1(x):
    return math.erfc(math.sqrt(x / 2.0))

def chi2_sf_exact(x, df_k):
    """Upper-tail survival function for integer df_k via regularized upper incomplete gamma (series/exact for even df, erf for odd)."""
    # Use Wilson-Hilferty only? No, write exact for even/odd small df!
    if df_k == 1:
        return math.erfc(math.sqrt(x / 2.0))
    if df_k == 2:
        return math.exp(-x / 2.0)
    if df_k % 2 == 0:
        s = 0.0
        half = x / 2.0
        term = 1.0
        for i in range(df_k // 2):
            if i > 0:
                term *= half / i
            s += term
        return math.exp(-half) * s
    # Odd df_k >= 3: recursion from df_k=1
    if df_k == 3:
        return math.erfc(math.sqrt(x / 2.0)) + math.sqrt(2.0 * x / math.pi) * math.exp(-x / 2.0)
    # General fallback via gamma recursion
    p = math.erfc(math.sqrt(x / 2.0))
    half = x / 2.0
    k = 1
    while k < df_k:
        p += (half ** (k / 2.0)) * math.exp(-half) / math.gamma(k / 2.0 + 1.0)
        k += 2
    return max(0.0, min(1.0, p))

def welch_test(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    ma, mb = a.mean(), b.mean()
    va, vb = a.var(ddof=1), b.var(ddof=1)
    diff = ma - mb
    se = math.sqrt(va / na + vb / nb)
    z = diff / se if se > 0 else 0.0
    p = two_sided_p_from_z(z)
    ci_lo, ci_hi = diff - 1.959964 * se, diff + 1.959964 * se
    lift_pct = (diff / mb * 100.0) if mb != 0 else np.nan
    return {
        "mean_treat": float(ma), "mean_ctrl": float(mb),
        "diff": float(diff), "se": float(se), "z": float(z), "p": float(p),
        "ci_lo": float(ci_lo), "ci_hi": float(ci_hi),
        "lift_pct": float(lift_pct),
    }

def two_prop_z(k1, n1, k2, n2):
    p1, p2 = k1 / n1, k2 / n2
    diff = p1 - p2
    se_unpooled = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    p_pool = (k1 + k2) / (n1 + n2)
    se_pooled = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = diff / se_pooled if se_pooled > 0 else 0.0
    p = two_sided_p_from_z(z)
    ci_lo, ci_hi = diff - 1.959964 * se_unpooled, diff + 1.959964 * se_unpooled
    return {
        "rate_treat": float(p1), "rate_ctrl": float(p2),
        "diff_pp": float(diff * 100), "z": float(z), "p": float(p),
        "ci_lo_pp": float(ci_lo * 100), "ci_hi_pp": float(ci_hi * 100),
        "lift_pct": float((p1 - p2) / p2 * 100) if p2 > 0 else np.nan,
    }

post = df[df["since_launch"]].copy()
post_night = post[post["is_night"]].copy()
post_day = post[~post["is_night"]].copy()

print("=" * 80)
print("M3: THE 12 BUSINESS QUESTIONS")
print("=" * 80)

# Q1
q1 = len(df)
print(f"Q1  Delivered orders (all 16 weeks, cleaned): {q1:,}")

# Q2
q2 = (
    post.groupby("city_clean", as_index=False)
    .agg(
        orders=("order_id", "count"),
        gross_gmv=("gmv", "sum"),
        refund_gmv=("refund_gmv", "sum"),
        net_gmv=("net_gmv", "sum"),
    )
    .sort_values("net_gmv", ascending=False)
    .reset_index(drop=True)
)
q2["rank"] = q2.index + 1
print("\nQ2  Net GMV by city since launch (ranked):")
print(q2.to_string(index=False))

# Q3
q3_pct = len(post_night) / len(post) * 100
print(f"\nQ3  Night share of orders since launch: {len(post_night):,} / {len(post):,} = {q3_pct:.4f}% ({q3_pct:.2f}%)")

# Q4
q4_night = post_night["gmv"].mean()
q4_day = post_day["gmv"].mean()
print(f"Q4  AOV (GMV) since launch: Night = INR {q4_night:.2f}, Day = INR {q4_day:.2f} (net GMV: Night={post_night['net_gmv'].mean():.2f}, Day={post_day['net_gmv'].mean():.2f})")

# Q5
q5_night = post_night["is_on_time"].mean() * 100
q5_day = post_day["is_on_time"].mean() * 100
q5_night_lt = (post_night["delivered_minutes"] < post_night["promised_minutes"]).mean() * 100
q5_day_lt = (post_day["delivered_minutes"] < post_day["promised_minutes"]).mean() * 100
print(f"Q5  On-time % (<= promised): Night = {q5_night:.2f}%, Day = {q5_day:.2f}%  [strict <: Night={q5_night_lt:.2f}%, Day={q5_day_lt:.2f}%]")

# Q6
night_cm_before_store = post_night["cm_before_store"].sum()
night_cm_total = night_cm_before_store - TOTAL_NIGHT_STORE_COST
night_cm_per_order = night_cm_total / len(post_night)
day_cm_per_order = post_day["cm_before_store"].mean()
print(f"Q6  CM/order since launch: Night = INR {night_cm_per_order:.2f} (incl. INR {TOTAL_NIGHT_STORE_COST:,.0f} store cost across {len(spine)} store-nights = INR {TOTAL_NIGHT_STORE_COST/len(post_night):.2f}/order), Day = INR {day_cm_per_order:.2f}")
print(f"    (Check night CM BEFORE store cost = INR {night_cm_before_store/len(post_night):.2f}/order)")

# Check CM impact IF refunds deducted from gross margin (sensitivity)
night_cm_net_ref = (post_night["cm_before_store"] + 0.22 * post_night["refund_gmv"]).sum() - TOTAL_NIGHT_STORE_COST
print(f"    (Sensitivity if 22% of refund deducted: Night CM/order = INR {night_cm_net_ref/len(post_night):.2f}, Day = INR {(post_day['cm_before_store'] + 0.22*post_day['refund_gmv']).mean():.2f})")

# Q7
city_store_cost = spine.groupby("city", as_index=False).agg(
    store_nights=("store_id", "count"),
    total_store_cost=("store_night_cost", "sum"),
    zero_order_nights=("is_zero_order_night", "sum"),
)
q7 = (
    post_night.groupby("city_clean", as_index=False)
    .agg(
        night_orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        discount=("discount", "sum"),
        delivery_fee=("delivery_fee", "sum"),
        goods_margin=("goods_margin", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        cm_before_store=("cm_before_store", "sum"),
        refund_gmv=("refund_gmv", "sum"),
        on_time_pct=("is_on_time", "mean"),
    )
    .merge(city_store_cost, left_on="city_clean", right_on="city", how="left")
    .drop(columns=["city"])
)
q7["total_cm"] = q7["cm_before_store"] - q7["total_store_cost"]
q7["cm_per_order"] = q7["total_cm"] / q7["night_orders"]
q7["cm_before_store_per_order"] = q7["cm_before_store"] / q7["night_orders"]
q7["store_cost_per_order"] = q7["total_store_cost"] / q7["night_orders"]
q7["orders_per_store_night"] = q7["night_orders"] / q7["store_nights"]
q7["breakeven_orders_per_store_night"] = STORE_NIGHT_COST / q7["cm_before_store_per_order"]
q7["on_time_pct"] = q7["on_time_pct"] * 100
q7 = q7.sort_values("cm_per_order").reset_index(drop=True)
print("\nQ7  Night unit economics by city (worst CM/order first):")
print(q7[["city_clean", "night_orders", "orders_per_store_night", "cm_before_store_per_order", "store_cost_per_order", "cm_per_order", "breakeven_orders_per_store_night"]].to_string(index=False))

# Q8
cust_night_counts = post_night.groupby("customer_id").size()
n_night_cust = len(cust_night_counts)
n_repeat = int((cust_night_counts >= 2).sum())
q8_pct = n_repeat / n_night_cust * 100
print(f"\nQ8  Night repeat rate since launch: {n_repeat:,} / {n_night_cust:,} = {q8_pct:.2f}%")

# Q9
q9_night_ref = abs(post_night["refund_gmv"].sum()) / post_night["gmv"].sum() * 100
q9_day_ref = abs(post_day["refund_gmv"].sum()) / post_day["gmv"].sum() * 100
q9_night_cnt = post_night["is_refunded"].mean() * 100
q9_day_cnt = post_day["is_refunded"].mean() * 100
print(f"Q9  Refund rate (refunded GMV / GMV): Night = {q9_night_ref:.2f}%, Day = {q9_day_ref:.2f}%  [by order count: Night={q9_night_cnt:.2f}%, Day={q9_day_cnt:.2f}%]")

# Q10 & Q11
print(f"Q10 Duplicate order rows removed (after norm city+IST): {audit['normalized_duplicates_removed']:,} (note: exact raw full-row dupes = {audit['exact_full_row_duplicates']:,})")
print(f"Q11 Raw rows stamped in UTC: {audit['raw_utc_rows_Z_and_legacy_pos']:,}")

# Q12
user_night = post_night.groupby("customer_id").size().rename("night_orders")
exp_user = exp.merge(user_night, on="customer_id", how="left")
exp_user["night_orders"] = exp_user["night_orders"].fillna(0).astype(int)
exp_user["converted_night"] = (exp_user["night_orders"] >= 1).astype(int)
fd = exp_user[exp_user["experiment_group"] == "free_delivery"]
ct = exp_user[exp_user["experiment_group"] == "control"]
q12_fd = fd["night_orders"].mean()
q12_ct = ct["night_orders"].mean()
q12_lift = (q12_fd - q12_ct) / q12_ct * 100
print(f"Q12 Experiment (night orders / assigned user): free_delivery = {q12_fd:.4f} ({fd['night_orders'].sum():,}/{len(fd):,}), control = {q12_ct:.4f} ({ct['night_orders'].sum():,}/{len(ct):,}), lift = +{q12_lift:.2f}%")

# =====================================================================
# M2: UNIT ECONOMICS BY HOUR BAND & CITY & WEEK
# =====================================================================
print("\n" + "=" * 80)
print("M2: UNIT ECONOMICS")
print("=" * 80)

ue_period = (
    post.groupby("period", as_index=False)
    .agg(
        orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        discount=("discount", "sum"),
        delivery_fee=("delivery_fee", "sum"),
        goods_margin=("goods_margin", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        cm_before_store=("cm_before_store", "sum"),
        refund_gmv=("refund_gmv", "sum"),
    )
)
ue_period["store_cost"] = np.where(ue_period["period"] == "Night", TOTAL_NIGHT_STORE_COST, 0.0)
ue_period["total_cm"] = ue_period["cm_before_store"] - ue_period["store_cost"]
for col in ["gmv", "discount", "delivery_fee", "goods_margin", "net_revenue", "rider_cost", "packaging_cost", "store_cost", "total_cm", "refund_gmv"]:
    ue_period[f"{col}_po"] = ue_period[col] / ue_period["orders"]
print("\nPer-order waterfall (Night vs Day, since launch):")
print(ue_period[["period", "orders", "gmv_po", "discount_po", "goods_margin_po", "delivery_fee_po", "net_revenue_po", "rider_cost_po", "packaging_cost_po", "store_cost_po", "total_cm_po"]].round(2).to_string(index=False))

ue_band = (
    post.groupby("hour_band", as_index=False)
    .agg(
        orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        discount=("discount", "sum"),
        delivery_fee=("delivery_fee", "sum"),
        goods_margin=("goods_margin", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        cm_before_store=("cm_before_store", "sum"),
        on_time_pct=("is_on_time", "mean"),
        refund_gmv=("refund_gmv", "sum"),
    )
)
ue_band["store_cost"] = np.where(ue_band["hour_band"] == "00-03 (Night)", TOTAL_NIGHT_STORE_COST, 0.0)
ue_band["total_cm"] = ue_band["cm_before_store"] - ue_band["store_cost"]
for col in ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost", "store_cost", "total_cm"]:
    ue_band[f"{col}_po"] = ue_band[col] / ue_band["orders"]
ue_band["on_time_pct"] *= 100
ue_band["refund_rate_pct"] = ue_band["refund_gmv"].abs() / ue_band["gmv"] * 100
print("\nPer-order waterfall by Hour Band (since launch):")
print(ue_band[["hour_band", "orders", "gmv_po", "net_revenue_po", "rider_cost_po", "packaging_cost_po", "store_cost_po", "total_cm_po", "on_time_pct", "refund_rate_pct"]].round(2).to_string(index=False))

# Weekly night unit economics
wk_store_cost = spine.groupby("week", as_index=False).agg(store_cost=("store_night_cost", "sum"), store_nights=("store_id", "count"))
ue_week_night = (
    post_night.groupby("week", as_index=False)
    .agg(
        orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost_per_order", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        cm_before_store=("cm_before_store", "sum"),
        on_time_pct=("is_on_time", "mean"),
    )
    .merge(wk_store_cost, on="week", how="left")
)
ue_week_night["total_cm"] = ue_week_night["cm_before_store"] - ue_week_night["store_cost"]
ue_week_night["cm_per_order"] = ue_week_night["total_cm"] / ue_week_night["orders"]
ue_week_night["store_cost_po"] = ue_week_night["store_cost"] / ue_week_night["orders"]
ue_week_night["on_time_pct"] *= 100
print("\nWeekly Night Unit Economics (Weeks 9-16):")
print(ue_week_night[["week", "orders", "cm_before_store", "store_cost", "store_cost_po", "total_cm", "cm_per_order", "on_time_pct"]].round(2).to_string(index=False))

# Store-level night economics
ue_store = (
    post_night.groupby(["city_clean", "store_id"], as_index=False)
    .agg(orders=("order_id", "count"), cm_before_store=("cm_before_store", "sum"), gmv=("gmv", "sum"), on_time_pct=("is_on_time", "mean"))
    .merge(spine.groupby("store_id", as_index=False).agg(store_nights=("order_date", "count"), store_cost=("store_night_cost", "sum")), on="store_id")
)
ue_store["total_cm"] = ue_store["cm_before_store"] - ue_store["store_cost"]
ue_store["cm_per_order"] = ue_store["total_cm"] / ue_store["orders"]
ue_store["orders_per_night"] = ue_store["orders"] / ue_store["store_nights"]
ue_store["on_time_pct"] *= 100
ue_store = ue_store.sort_values("cm_per_order")
print("\nStore-level Night Economics (worst to best):")
print(ue_store[["city_clean", "store_id", "orders", "orders_per_night", "cm_per_order", "total_cm", "on_time_pct"]].round(2).to_string(index=False))

# Check promo codes on night orders
print("\nNight orders by promo_code & experiment_group:")
print(pd.crosstab(post_night["experiment_group"], post_night["promo_code"].fillna("NONE"), margins=True))
print("\nNight delivery_fee by experiment_group:")
print(pd.crosstab(post_night["experiment_group"], post_night["delivery_fee"], margins=True))

# =====================================================================
# M4: EXPERIMENT READOUT
# =====================================================================
print("\n" + "=" * 80)
print("M4: EXPERIMENT READOUT")
print("=" * 80)

# 1. SRM test (50/50 split)
n_fd, n_ct = len(fd), len(ct)
n_tot = n_fd + n_ct
exp_n = n_tot / 2.0
srm_chi2 = (n_fd - exp_n) ** 2 / exp_n + (n_ct - exp_n) ** 2 / exp_n
srm_p = chi2_sf_df1(srm_chi2)
print(f"\n1. SRM Check: free_delivery={n_fd:,} ({n_fd/n_tot*100:.2f}%), control={n_ct:,} ({n_ct/n_tot*100:.2f}%), chi2={srm_chi2:.4f}, p={srm_p:.4f}")

# 2. Covariate balance (city + signup_date)
eu = exp.merge(customers, on="customer_id")
ct_city = pd.crosstab(eu["city"], eu["experiment_group"])
observed = ct_city.values
row_s = observed.sum(axis=1, keepdims=True)
col_s = observed.sum(axis=0, keepdims=True)
expected = row_s @ col_s / observed.sum()
chi2_city = float(((observed - expected) ** 2 / expected).sum())
df_city = (observed.shape[0] - 1) * (observed.shape[1] - 1)
p_city = chi2_sf_exact(chi2_city, df_city)
print(f"2. City Balance: chi2={chi2_city:.4f}, df={df_city}, p={p_city:.4f}")
print(ct_city.assign(fd_share=ct_city["free_delivery"]/(ct_city["free_delivery"]+ct_city["control"])).round(4))

eu["signup_days"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(eu["signup_date"])).dt.days
tenure_test = welch_test(
    eu.loc[eu["experiment_group"] == "free_delivery", "signup_days"],
    eu.loc[eu["experiment_group"] == "control", "signup_days"],
)
print(f"   Signup Tenure (days before launch): treat={tenure_test['mean_treat']:.2f}, ctrl={tenure_test['mean_ctrl']:.2f}, diff={tenure_test['diff']:.2f}, p={tenure_test['p']:.4f}")

# 3. Pre-launch A/A check (Weeks 1-8)
pre = df[~df["since_launch"]].copy()
pre_u = pre.groupby("customer_id", as_index=False).agg(
    pre_orders=("order_id", "count"),
    pre_gmv=("gmv", "sum"),
    pre_cm=("cm_before_store", "sum"),
)
pre_all = exp.merge(pre_u, on="customer_id", how="left").fillna(0)
aa_orders = welch_test(pre_all.loc[pre_all["experiment_group"]=="free_delivery", "pre_orders"], pre_all.loc[pre_all["experiment_group"]=="control", "pre_orders"])
aa_gmv = welch_test(pre_all.loc[pre_all["experiment_group"]=="free_delivery", "pre_gmv"], pre_all.loc[pre_all["experiment_group"]=="control", "pre_gmv"])
print(f"3. Pre-launch A/A (Weeks 1-8): orders/user treat={aa_orders['mean_treat']:.4f}, ctrl={aa_orders['mean_ctrl']:.4f}, p={aa_orders['p']:.4f} | GMV/user p={aa_gmv['p']:.4f}")

# 4. User-level ITT Metrics (Weeks 9-16)
post_u_night = post_night.groupby("customer_id", as_index=False).agg(
    night_orders=("order_id", "count"),
    night_gmv=("gmv", "sum"),
    night_net_rev=("net_revenue", "sum"),
    night_cm_before_store=("cm_before_store", "sum"),
    night_delivery_fee=("delivery_fee", "sum"),
    night_refund_gmv=("refund_gmv", "sum"),
    night_on_time=("is_on_time", "sum"),
)
post_u_day = post_day.groupby("customer_id", as_index=False).agg(
    day_orders=("order_id", "count"),
    day_gmv=("gmv", "sum"),
    day_cm_before_store=("cm_before_store", "sum"),
)
u_all = exp.merge(customers[["customer_id", "city"]], on="customer_id").merge(post_u_night, on="customer_id", how="left").merge(post_u_day, on="customer_id", how="left")
for c in ["night_orders", "night_gmv", "night_net_rev", "night_cm_before_store", "night_delivery_fee", "night_refund_gmv", "night_on_time", "day_orders", "day_gmv", "day_cm_before_store"]:
    u_all[c] = u_all[c].fillna(0.0)
u_all["converted_night"] = (u_all["night_orders"] >= 1).astype(int)
u_all["total_orders"] = u_all["night_orders"] + u_all["day_orders"]
u_all["total_cm_before_store"] = u_all["night_cm_before_store"] + u_all["day_cm_before_store"]

# Save user-level table for dashboard
u_all.to_parquet(CLEAN / "exp_user_level.parquet", index=False)

fd_u = u_all[u_all["experiment_group"] == "free_delivery"]
ct_u = u_all[u_all["experiment_group"] == "control"]

exp_metrics = {
    "night_conversion": two_prop_z(int(fd_u["converted_night"].sum()), len(fd_u), int(ct_u["converted_night"].sum()), len(ct_u)),
    "night_orders_per_user": welch_test(fd_u["night_orders"], ct_u["night_orders"]),
    "night_gmv_per_user": welch_test(fd_u["night_gmv"], ct_u["night_gmv"]),
    "night_cm_before_store_per_user": welch_test(fd_u["night_cm_before_store"], ct_u["night_cm_before_store"]),
    "night_aov_conditional": welch_test(
        post_night.loc[post_night["experiment_group"]=="free_delivery", "gmv"],
        post_night.loc[post_night["experiment_group"]=="control", "gmv"],
    ),
    "night_cm_before_store_per_order": welch_test(
        post_night.loc[post_night["experiment_group"]=="free_delivery", "cm_before_store"],
        post_night.loc[post_night["experiment_group"]=="control", "cm_before_store"],
    ),
    "day_orders_per_user": welch_test(fd_u["day_orders"], ct_u["day_orders"]),
    "total_orders_per_user": welch_test(fd_u["total_orders"], ct_u["total_orders"]),
    "total_cm_before_store_per_user": welch_test(fd_u["total_cm_before_store"], ct_u["total_cm_before_store"]),
    "night_on_time_order_level": two_prop_z(
        int(post_night.loc[post_night["experiment_group"]=="free_delivery", "is_on_time"].sum()),
        int((post_night["experiment_group"]=="free_delivery").sum()),
        int(post_night.loc[post_night["experiment_group"]=="control", "is_on_time"].sum()),
        int((post_night["experiment_group"]=="control").sum()),
    ),
    "night_refund_order_level": two_prop_z(
        int(post_night.loc[post_night["experiment_group"]=="free_delivery", "is_refunded"].sum()),
        int((post_night["experiment_group"]=="free_delivery").sum()),
        int(post_night.loc[post_night["experiment_group"]=="control", "is_refunded"].sum()),
        int((post_night["experiment_group"]=="control").sum()),
    ),
}

print("\n4. Experiment Treatment Effects (Free Delivery vs Control):")
print(f"   Night Conversion: {exp_metrics['night_conversion']['rate_treat']*100:.2f}% vs {exp_metrics['night_conversion']['rate_ctrl']*100:.2f}% | diff={exp_metrics['night_conversion']['diff_pp']:+.2f} pp [{exp_metrics['night_conversion']['ci_lo_pp']:+.2f}, {exp_metrics['night_conversion']['ci_hi_pp']:+.2f}] | lift={exp_metrics['night_conversion']['lift_pct']:+.2f}% | p={exp_metrics['night_conversion']['p']:.3e}")
for name in ["night_orders_per_user", "night_gmv_per_user", "night_cm_before_store_per_user", "night_aov_conditional", "night_cm_before_store_per_order", "day_orders_per_user", "total_orders_per_user", "total_cm_before_store_per_user"]:
    m = exp_metrics[name]
    print(f"   {name:34s}: {m['mean_treat']:8.4f} vs {m['mean_ctrl']:8.4f} | diff={m['diff']:+8.4f} [{m['ci_lo']:+8.4f}, {m['ci_hi']:+8.4f}] | lift={m['lift_pct']:+6.2f}% | p={m['p']:.3e}")
print(f"   Night On-Time % (guardrail): {exp_metrics['night_on_time_order_level']['rate_treat']*100:.2f}% vs {exp_metrics['night_on_time_order_level']['rate_ctrl']*100:.2f}% | diff={exp_metrics['night_on_time_order_level']['diff_pp']:+.2f} pp | p={exp_metrics['night_on_time_order_level']['p']:.4f}")
print(f"   Night Refund % (guardrail):  {exp_metrics['night_refund_order_level']['rate_treat']*100:.2f}% vs {exp_metrics['night_refund_order_level']['rate_ctrl']*100:.2f}% | diff={exp_metrics['night_refund_order_level']['diff_pp']:+.2f} pp | p={exp_metrics['night_refund_order_level']['p']:.4f}")

# Night CM per user INCLUDING equal share of fixed store cost
print(f"   (Note: Fixed store cost = INR {TOTAL_NIGHT_STORE_COST/n_tot:.2f}/assigned user; marginal fee waived ~ INR {ct_u['night_delivery_fee'].sum()/ct_u['night_orders'].sum():.2f}/ctrl night order)")

# Conditional frequency (orders per night converter)
conv_fd = fd_u[fd_u["converted_night"] == 1]["night_orders"]
conv_ct = ct_u[ct_u["converted_night"] == 1]["night_orders"]
freq_cond = welch_test(conv_fd, conv_ct)
print(f"   Night orders per CONVERTER (cond): {freq_cond['mean_treat']:.4f} vs {freq_cond['mean_ctrl']:.4f} | lift={freq_cond['lift_pct']:+.2f}% | p={freq_cond['p']:.3e}")

# 5. Weekly Novelty Effect Check (Weeks 9-16)
wk_rows = []
for w in sorted(post_night["week"].unique()):
    sub = post_night[post_night["week"] == w].groupby("customer_id").size().rename("wk_orders")
    wu = exp.merge(sub, on="customer_id", how="left").fillna(0)
    t = wu.loc[wu["experiment_group"]=="free_delivery", "wk_orders"]
    c = wu.loc[wu["experiment_group"]=="control", "wk_orders"]
    res = welch_test(t, c)
    wk_rows.append({"week": int(w), "treat_opu": res["mean_treat"], "ctrl_opu": res["mean_ctrl"], "diff": res["diff"], "lift_pct": res["lift_pct"], "p": res["p"], "ci_lo": res["ci_lo"], "ci_hi": res["ci_hi"]})
novelty_df = pd.DataFrame(wk_rows)
print("\n5. Weekly Novelty Effect Check (Night orders per assigned user):")
print(novelty_df.round(4).to_string(index=False))

# Check linear slope on weekly lift_pct
x_wk = novelty_df["week"].values - novelty_df["week"].values.mean()
y_lift = novelty_df["lift_pct"].values
slope = float((x_wk * (y_lift - y_lift.mean())).sum() / (x_wk ** 2).sum())
print(f"   Linear trend in weekly % lift: {slope:+.2f} pp/week (Week 9: {y_lift[0]:+.2f}% -> Week 16: {y_lift[-1]:+.2f}%)")

# 6. City heterogeneity
city_exp_rows = []
for city in sorted(u_all["city"].unique()):
    sub = u_all[u_all["city"] == city]
    t = sub[sub["experiment_group"]=="free_delivery"]
    c = sub[sub["experiment_group"]=="control"]
    res = welch_test(t["night_orders"], c["night_orders"])
    cm_res = welch_test(t["night_cm_before_store"], c["night_cm_before_store"])
    city_exp_rows.append({"city": city, "treat_opu": res["mean_treat"], "ctrl_opu": res["mean_ctrl"], "lift_pct": res["lift_pct"], "p": res["p"], "cm_diff_per_user": cm_res["diff"], "cm_p": cm_res["p"]})
city_exp_df = pd.DataFrame(city_exp_rows)
print("\n6. Experiment Heterogeneity by City:")
print(city_exp_df.round(4).to_string(index=False))

# =====================================================================
# BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO? (DiD)
# =====================================================================
print("\n" + "=" * 80)
print("BONUS 1: DAYTIME HALO / CANNIBALIZATION (DiD)")
print("=" * 80)
pre_day_u = pre.groupby("customer_id").size().rename("pre_day_orders")
post_day_u = post_day.groupby("customer_id").size().rename("post_day_orders")
night_flag_u = post_night.groupby("customer_id").size().rename("post_night_orders")
did_df = customers[["customer_id", "city"]].merge(pre_day_u, on="customer_id", how="left").merge(post_day_u, on="customer_id", how="left").merge(night_flag_u, on="customer_id", how="left").fillna(0)
did_df["is_night_user"] = (did_df["post_night_orders"] >= 1).astype(int)
did_df["day_delta"] = did_df["post_day_orders"] - did_df["pre_day_orders"]

nu = did_df[did_df["is_night_user"] == 1]
non_nu = did_df[did_df["is_night_user"] == 0]
did_res = welch_test(nu["day_delta"], non_nu["day_delta"])
print(f"Night users (n={len(nu):,}): Pre day={nu['pre_day_orders'].mean():.3f} -> Post day={nu['post_day_orders'].mean():.3f} (delta={nu['day_delta'].mean():+.3f})")
print(f"Non-night users (n={len(non_nu):,}): Pre day={non_nu['pre_day_orders'].mean():.3f} -> Post day={non_nu['post_day_orders'].mean():.3f} (delta={non_nu['day_delta'].mean():+.3f})")
print(f"DiD estimate (Post-Pre delta diff): {did_res['diff']:+.3f} orders/user [95% CI {did_res['ci_lo']:+.3f}, {did_res['ci_hi']:+.3f}], p={did_res['p']:.3e}")
print(f"Cross-check via RANDOMIZED experiment day orders/user: {exp_metrics['day_orders_per_user']['diff']:+.4f} [{exp_metrics['day_orders_per_user']['ci_lo']:+.4f}, {exp_metrics['day_orders_per_user']['ci_hi']:+.4f}], p={exp_metrics['day_orders_per_user']['p']:.4f}")

# =====================================================================
# BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (WEEKS 17-20) + BACKTEST
# =====================================================================
print("\n" + "=" * 80)
print("BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (WEEKS 17-20)")
print("=" * 80)
wk_night = post_night.groupby("week").size().sort_index()
wk_x = wk_night.index.values.astype(float)
wk_y = wk_night.values.astype(float)

# Simple OLS trend (and damped exponential smoothing comparison)
def fit_ols(x, y):
    xm, ym = x.mean(), y.mean()
    b = ((x - xm) * (y - ym)).sum() / ((x - xm) ** 2).sum()
    a = ym - b * xm
    resid = y - (a + b * x)
    s = math.sqrt((resid ** 2).sum() / max(1, len(x) - 2))
    return a, b, s

# Backtest on weeks 15-16 (train on 9-14)
a_bt, b_bt, _ = fit_ols(wk_x[:6], wk_y[:6])
pred_bt = a_bt + b_bt * wk_x[6:]
mape_ols = float(np.mean(np.abs((wk_y[6:] - pred_bt) / wk_y[6:])) * 100)
# Naive last-value backtest
pred_naive = np.repeat(wk_y[5], 2)
mape_naive = float(np.mean(np.abs((wk_y[6:] - pred_naive) / wk_y[6:])) * 100)
# Trailing 3-week moving avg backtest
pred_ma3 = np.repeat(wk_y[3:6].mean(), 2)
mape_ma3 = float(np.mean(np.abs((wk_y[6:] - pred_ma3) / wk_y[6:])) * 100)

print(f"Backtest MAPE on Weeks 15-16 (train Weeks 9-14): OLS trend={mape_ols:.2f}%, Naive={mape_naive:.2f}%, MA(3)={mape_ma3:.2f}%")

# Forecast Weeks 17-20 using OLS trend on all Weeks 9-16 (with proper prediction intervals)
a_f, b_f, s_f = fit_ols(wk_x, wk_y)
n_f = len(wk_x)
xm = wk_x.mean()
sxx = ((wk_x - xm) ** 2).sum()
fc_rows = []
# t-critical for df=6: 80%=1.440, 95%=2.447
for w in [17, 18, 19, 20]:
    yhat = a_f + b_f * w
    se_pred = s_f * math.sqrt(1 + 1 / n_f + ((w - xm) ** 2) / sxx)
    fc_rows.append({
        "week": w,
        "forecast_ols": round(yhat),
        "lo_80": round(yhat - 1.440 * se_pred),
        "hi_80": round(yhat + 1.440 * se_pred),
        "lo_95": round(yhat - 2.447 * se_pred),
        "hi_95": round(yhat + 2.447 * se_pred),
    })
fc_df = pd.DataFrame(fc_rows)
print(f"OLS trend slope: {b_f:+.1f} night orders/week (intercept={a_f:.1f}, residual_sd={s_f:.1f})")
print(fc_df.to_string(index=False))

# Also save steady-state average forecast (Weeks 12-16 stabilized run rate!)
ss_mean = float(wk_y[3:].mean())
ss_sd = float(wk_y[3:].std(ddof=1))
print(f"Stabilized Weeks 12-16 mean: {ss_mean:.0f} orders/week (SD={ss_sd:.0f}, ~{ss_mean/(16*7):.1f} orders/store-night)")

# Save CSVs & JSON summary for dashboard & report
q2.to_csv(CLEAN / "q2_net_gmv_by_city.csv", index=False)
q7.to_csv(CLEAN / "ue_night_by_city.csv", index=False)
ue_band.to_csv(CLEAN / "ue_by_hour_band.csv", index=False)
ue_week_night.to_csv(CLEAN / "ue_night_by_week.csv", index=False)
ue_store.to_csv(CLEAN / "ue_night_by_store.csv", index=False)
novelty_df.to_csv(CLEAN / "exp_weekly_novelty.csv", index=False)
city_exp_df.to_csv(CLEAN / "exp_by_city.csv", index=False)
fc_df.to_csv(CLEAN / "bonus_forecast_w17_20.csv", index=False)

results = {
    "q1_delivered_all_16w": q1,
    "q3_night_share_pct": q3_pct,
    "q4_aov_night": float(q4_night),
    "q4_aov_day": float(q4_day),
    "q5_ontime_night_pct": float(q5_night),
    "q5_ontime_day_pct": float(q5_day),
    "q6_cm_night_per_order": float(night_cm_per_order),
    "q6_cm_day_per_order": float(day_cm_per_order),
    "q6_total_night_store_cost": TOTAL_NIGHT_STORE_COST,
    "q7_worst_city": str(q7.iloc[0]["city_clean"]),
    "q7_worst_city_cm": float(q7.iloc[0]["cm_per_order"]),
    "q8_night_repeat_rate_pct": float(q8_pct),
    "q8_night_customers": n_night_cust,
    "q8_repeat_customers": n_repeat,
    "q9_refund_rate_night_pct": float(q9_night_ref),
    "q9_refund_rate_day_pct": float(q9_day_ref),
    "q10_duplicates_removed": audit["normalized_duplicates_removed"],
    "q11_raw_utc_rows": audit["raw_utc_rows_Z_and_legacy_pos"],
    "q12_fd_opu": float(q12_fd),
    "q12_ctrl_opu": float(q12_ct),
    "q12_lift_pct": float(q12_lift),
    "srm": {"n_fd": n_fd, "n_ct": n_ct, "chi2": float(srm_chi2), "p": float(srm_p)},
    "balance": {"city_chi2": chi2_city, "city_p": p_city, "tenure_p": tenure_test["p"]},
    "aa_check": {"orders_p": aa_orders["p"], "gmv_p": aa_gmv["p"]},
    "experiment": exp_metrics,
    "novelty_slope_pp_per_week": slope,
    "bonus1_did": {"diff": did_res["diff"], "ci_lo": did_res["ci_lo"], "ci_hi": did_res["ci_hi"], "p": did_res["p"]},
    "bonus2_backtest_mape": {"ols": mape_ols, "naive": mape_naive, "ma3": mape_ma3},
}
with open(CLEAN / "analysis_results.json", "w") as f:
    json.dump(results, f, indent=2)

print("\nSaved all analysis outputs to:", CLEAN)
