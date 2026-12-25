"""
Zippto Night Owl — Full Cleaning Pipeline & Audit (M1)
Outputs:
  - data/clean/orders_clean.parquet      (cleaned DELIVERED orders joined with refunds, stores, customers, experiment, rider cost)
  - data/clean/store_nights.parquet      (complete spine of night_enabled stores x nights since launch, incl. zero-order nights)
  - data/clean/dq_audit.json             (exact before/after counts & issue table for M1)
  - data/clean/all_non_test_dedup.parquet (all cleaned statuses for audit)
"""
import json
from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00")

# 1. Load raw files
orders_raw = pd.read_csv(
    RAW / "orders.csv",
    dtype={"order_id": str, "customer_id": str, "store_id": str, "rider_id": str,
           "city": str, "created_at": str, "source_system": str, "status": str, "promo_code": str},
)
customers = pd.read_csv(RAW / "customers.csv")
stores = pd.read_csv(RAW / "stores.csv")
riders = pd.read_csv(RAW / "riders.csv")
exp = pd.read_csv(RAW / "experiment_assignment.csv")
cost_rider = pd.read_csv(RAW / "cost_rider_by_hour.csv")
with open(RAW / "cost_sheet.json") as f:
    cost_sheet = json.load(f)

raw_count = len(orders_raw)
raw_utc_rows = int(orders_raw["created_at"].str.endswith("Z").sum())
raw_legacy_pos = int((orders_raw["source_system"] == "legacy_pos").sum())
assert raw_utc_rows == raw_legacy_pos, "UTC Z flag and legacy_pos mismatch!"

# 2. Standardize city spellings
df = orders_raw.copy()
df["city_clean"] = df["city"].str.strip().str.lower().map(CITY_MAP)
city_noncanonical_rows = int((df["city"] != df["city_clean"]).sum())
assert df["city_clean"].isna().sum() == 0

# 3. Convert UTC timestamps to IST (Asia/Kolkata = UTC+5:30)
is_utc = df["source_system"] == "legacy_pos"
df["was_utc"] = is_utc
ts_utc = pd.to_datetime(df.loc[is_utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist = pd.to_datetime(df.loc[~is_utc, "created_at"])
df["created_at_ist"] = pd.NaT
df.loc[is_utc, "created_at_ist"] = ts_utc
df.loc[~is_utc, "created_at_ist"] = ts_ist

# Check UTC->IST boundary flips on raw rows
raw_naive_utc = pd.to_datetime(df.loc[is_utc, "created_at"].str.replace("Z", "", regex=False))
utc_flip_night_day = int((raw_naive_utc.dt.hour.between(0, 3) != df.loc[is_utc, "created_at_ist"].dt.hour.between(0, 3)).sum())
utc_flip_launch = int(((raw_naive_utc >= LAUNCH_TS) != (df.loc[is_utc, "created_at_ist"] >= LAUNCH_TS)).sum())

# 4. Deduplicate AFTER normalizing city & IST timestamp
exact_dup_rows = int(orders_raw.duplicated(keep="first").sum())
# Prefer keeping 'app' over 'legacy_pos' deterministically when duplicated
df["_src_rank"] = np.where(df["source_system"] == "app", 0, 1)
df = df.sort_values(["order_id", "_src_rank", "created_at_ist"]).reset_index(drop=True)
dup_mask = df.duplicated(subset=["order_id"], keep="first")
dup_removed = int(dup_mask.sum())
dup_by_status = df.loc[dup_mask, "status"].value_counts().to_dict()
dup_by_test = {str(k): int(v) for k, v in df.loc[dup_mask, "is_test"].value_counts().items()}
df_dedup = df.loc[~dup_mask].drop(columns=["_src_rank"]).copy()

# 5. Remove test orders (is_test == True)
test_mask = df_dedup["is_test"] == True
test_removed_after_dedup = int(test_mask.sum())
raw_test_rows = int((orders_raw["is_test"] == True).sum())
df_clean_all = df_dedup.loc[~test_mask].copy()

# 6. Check refund & cancelled counts
refund_rows_raw = int((orders_raw["status"] == "REFUNDED").sum())
refunds = df_clean_all[df_clean_all["status"] == "REFUNDED"].copy()
refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
refund_agg = (
    refunds.groupby("base_order_id", as_index=False)
    .agg(
        refund_gmv=("gmv", "sum"),  # negative
        refund_count=("order_id", "count"),
        refund_created_at_ist=("created_at_ist", "min"),
    )
)
cancelled_rows_clean = int((df_clean_all["status"] == "CANCELLED").sum())
cancelled_rows_raw = int((orders_raw["status"] == "CANCELLED").sum())

# 7. Filter DELIVERED orders as base & left-join refunds by base_order_id
delivered = df_clean_all[df_clean_all["status"] == "DELIVERED"].copy()
delivered = delivered.merge(refund_agg, left_on="order_id", right_on="base_order_id", how="left")
delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)
delivered["refund_count"] = delivered["refund_count"].fillna(0).astype(int)
delivered["is_refunded"] = delivered["refund_count"] > 0
delivered.drop(columns=["base_order_id"], inplace=True)

# Assert 100% of refunds linked cleanly to a delivered order
assert delivered["refund_count"].sum() == len(refunds), "Unmatched refund rows!"

# 8. Enrich with stores, customers, experiment, rider costs, time features
delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
delivered = delivered.merge(customers[["customer_id", "signup_date"]], on="customer_id", how="left")
delivered = delivered.merge(exp[["customer_id", "experiment_group", "assigned_at"]], on="customer_id", how="left")

delivered["order_date"] = delivered["created_at_ist"].dt.floor("D")
delivered["hour"] = delivered["created_at_ist"].dt.hour
delivered["is_night"] = delivered["hour"].between(0, 3)
delivered["period"] = np.where(delivered["is_night"], "Night", "Day")
delivered["since_launch"] = delivered["created_at_ist"] >= LAUNCH_TS
delivered["week"] = ((delivered["created_at_ist"] - pd.Timestamp("2026-08-03 00:00:00")).dt.days // 7) + 1
delivered["day_of_week"] = delivered["created_at_ist"].dt.day_name()

# Hour bands for unit economics & dashboard
def map_hour_band(h):
    if 0 <= h <= 3:
        return "00-03 (Night)"
    if 4 <= h <= 5:
        return "04-05 (Early Morning)"
    if 6 <= h <= 11:
        return "06-11 (Morning)"
    if 12 <= h <= 17:
        return "12-17 (Afternoon)"
    if 18 <= h <= 21:
        return "18-21 (Evening)"
    return "22-23 (Late Night)"

delivered["hour_band"] = delivered["hour"].map(map_hour_band)

# Rider cost & unit economics
delivered = delivered.merge(cost_rider, on="hour", how="left")
gm_rate = cost_sheet["gross_margin_on_goods"]
pkg_cost = cost_sheet["packaging_cost_per_order"]
store_night_cost = cost_sheet["night_store_cost_per_store_per_night_inr"]

delivered["net_gmv"] = delivered["gmv"] + delivered["refund_gmv"]
delivered["goods_margin"] = gm_rate * (delivered["gmv"] - delivered["discount"])
delivered["net_revenue"] = delivered["goods_margin"] + delivered["delivery_fee"]
delivered["packaging_cost"] = pkg_cost
delivered["cm_before_store"] = delivered["net_revenue"] - delivered["rider_cost_per_order"] - delivered["packaging_cost"]
delivered["is_on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

# 9. Inspect dates on boundary (especially 2026-11-23!)
print("=== Orders by date on the tail (last 5 dates) ===")
print(delivered.groupby("order_date").agg(
    total=("order_id", "count"),
    night=("is_night", "sum"),
    day=("is_night", lambda s: (~s).sum()),
    min_ts=("created_at_ist", "min"),
    max_ts=("created_at_ist", "max"),
).tail(5).to_string())

print("\n=== Orders by week (1-16+) ===")
print(delivered.groupby("week").agg(
    total=("order_id", "count"),
    night=("is_night", "sum"),
    day=("is_night", lambda s: (~s).sum()),
    min_date=("order_date", "min"),
    max_date=("order_date", "max"),
).to_string())

# 10. Build complete store-nights spine for night-enabled stores since launch
night_stores = stores[stores["night_enabled"] == True][["store_id", "city"]].copy()
night_dates = sorted(delivered.loc[delivered["since_launch"] & delivered["is_night"], "order_date"].unique())
all_post_dates = pd.date_range(start=LAUNCH_TS.floor("D"), end=delivered["order_date"].max(), freq="D")

print(f"\nNight dates with >=1 order: {len(night_dates)} ({night_dates[0].date()} to {night_dates[-1].date()})")
print(f"All calendar dates from launch to max order_date: {len(all_post_dates)} ({all_post_dates[0].date()} to {all_post_dates[-1].date()})")

# Check 2026-11-23 specifically
last_day = delivered[delivered["order_date"] == delivered["order_date"].max()]
print(f"\nLast date ({delivered['order_date'].max().date()}) night orders by store: {last_day[last_day['is_night']].groupby('store_id').size().to_dict()}")
print(f"Last date ({delivered['order_date'].max().date()}) total night orders: {last_day['is_night'].sum()}, hour range: {last_day['hour'].min()}-{last_day['hour'].max()}")

# Build spine across all calendar dates with night window (since launch through max date)
spine = night_stores.assign(_k=1).merge(pd.DataFrame({"order_date": all_post_dates, "_k": 1}), on="_k").drop(columns=["_k"])
night_store_counts = (
    delivered[delivered["since_launch"] & delivered["is_night"]]
    .groupby(["store_id", "order_date"], as_index=False)
    .agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_net_rev=("net_revenue", "sum"),
        night_cm_before_store=("cm_before_store", "sum"),
    )
)
spine = spine.merge(night_store_counts, on=["store_id", "order_date"], how="left")
for c in ["night_orders", "night_gmv", "night_net_rev", "night_cm_before_store"]:
    spine[c] = spine[c].fillna(0)
spine["night_orders"] = spine["night_orders"].astype(int)
spine["store_night_cost"] = store_night_cost
spine["is_zero_order_night"] = spine["night_orders"] == 0
spine["allocated_cost_per_order"] = np.where(spine["night_orders"] > 0, store_night_cost / spine["night_orders"], np.nan)
spine["week"] = ((spine["order_date"] - pd.Timestamp("2026-08-03 00:00:00")).dt.days // 7) + 1

print(f"\n=== Store-nights summary (using {len(all_post_dates)} calendar nights: {all_post_dates[0].date()} to {all_post_dates[-1].date()}) ===")
print("Total store-nights:", len(spine))
print("Zero-order store-nights:", int(spine["is_zero_order_night"].sum()))
print("Zero-order store-nights by date:", spine[spine["is_zero_order_night"]].groupby("order_date").size().to_dict())
print("Zero-order store-nights by city:", spine[spine["is_zero_order_night"]].groupby("city").size().to_dict())
print("Zero-order store-nights by store:", spine[spine["is_zero_order_night"]].groupby("store_id").size().to_dict())

# Also check allocated store cost per order merged back into delivered (for store-nights with orders)
delivered = delivered.merge(
    spine[["store_id", "order_date", "allocated_cost_per_order", "night_orders"]].rename(
        columns={"allocated_cost_per_order": "store_night_cost_alloc", "night_orders": "store_night_order_count"}
    ),
    on=["store_id", "order_date"],
    how="left",
)
# Only night orders since launch carry the store_night_cost_alloc
delivered["store_night_cost_alloc"] = np.where(delivered["since_launch"] & delivered["is_night"], delivered["store_night_cost_alloc"], 0.0)
delivered["cm_after_store_no_zero"] = delivered["cm_before_store"] - delivered["store_night_cost_alloc"]

# Save outputs
delivered.to_parquet(CLEAN / "orders_clean.parquet", index=False)
spine.to_parquet(CLEAN / "store_nights.parquet", index=False)

audit = {
    "raw_rows": raw_count,
    "raw_utc_rows_Z_and_legacy_pos": raw_utc_rows,
    "utc_flip_night_day_raw_rows": utc_flip_night_day,
    "utc_flip_launch_raw_rows": utc_flip_launch,
    "city_noncanonical_rows": city_noncanonical_rows,
    "exact_full_row_duplicates": exact_dup_rows,
    "normalized_duplicates_removed": dup_removed,
    "duplicates_removed_by_status": {k: int(v) for k, v in dup_by_status.items()},
    "duplicates_removed_by_is_test": dup_by_test,
    "raw_test_rows": raw_test_rows,
    "test_rows_removed_after_dedup": test_removed_after_dedup,
    "raw_refund_rows": refund_rows_raw,
    "clean_refund_rows_linked": int(len(refunds)),
    "raw_cancelled_rows": cancelled_rows_raw,
    "clean_cancelled_rows_excluded": cancelled_rows_clean,
    "clean_delivered_orders_all_16w": int(len(delivered)),
    "clean_delivered_orders_since_launch": int(delivered["since_launch"].sum()),
    "clean_night_delivered_since_launch": int((delivered["since_launch"] & delivered["is_night"]).sum()),
    "clean_day_delivered_since_launch": int((delivered["since_launch"] & (~delivered["is_night"])).sum()),
    "night_enabled_stores": int(len(night_stores)),
    "calendar_nights_since_launch": int(len(all_post_dates)),
    "total_store_nights": int(len(spine)),
    "zero_order_store_nights": int(spine["is_zero_order_night"].sum()),
}

with open(CLEAN / "dq_audit.json", "w") as f:
    json.dump(audit, f, indent=2)

print("\n=== DATA QUALITY AUDIT (M1) ===")
print(json.dumps(audit, indent=2))
print("\nSaved cleaned parquet files to:", CLEAN)
