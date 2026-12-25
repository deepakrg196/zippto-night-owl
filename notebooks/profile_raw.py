import json
import re
from pathlib import Path
import pandas as pd
import numpy as np

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

print("=" * 80)
print("ZIPPTO NIGHT OWL - RAW DATA PROFILING")
print("=" * 80)

# Load tables
orders = pd.read_csv(RAW / "orders.csv", dtype={"order_id": str, "customer_id": str, "store_id": str, "rider_id": str, "city": str, "created_at": str, "source_system": str, "status": str, "promo_code": str}, keep_default_na=True)
customers = pd.read_csv(RAW / "customers.csv")
stores = pd.read_csv(RAW / "stores.csv")
riders = pd.read_csv(RAW / "riders.csv")
exp = pd.read_csv(RAW / "experiment_assignment.csv")
cost_rider = pd.read_csv(RAW / "cost_rider_by_hour.csv")
with open(RAW / "cost_sheet.json") as f:
    cost_sheet = json.load(f)

for name, df in [("orders", orders), ("customers", customers), ("stores", stores), ("riders", riders), ("experiment_assignment", exp)]:
    print(f"\n--- {name}: shape={df.shape} ---")
    print("Columns & dtypes:", dict(df.dtypes))
    print("Nulls:", df.isna().sum()[df.isna().sum() > 0].to_dict())
    print("Exact duplicate rows:", int(df.duplicated().sum()))

print("\n--- cost_sheet.json ---")
print(json.dumps(cost_sheet, indent=2))

print("\n--- cost_rider_by_hour.csv ---")
print(cost_rider.to_string(index=False))

print("\n" + "=" * 80)
print("ORDERS DEEP PROFILING")
print("=" * 80)

print("\n1. status value_counts:")
print(orders["status"].value_counts(dropna=False))

print("\n2. is_test value_counts:")
print(orders["is_test"].value_counts(dropna=False))

print("\n3. source_system value_counts:")
print(orders["source_system"].value_counts(dropna=False))

print("\n4. city value_counts (exact raw strings with repr):")
for val, cnt in orders["city"].value_counts(dropna=False).items():
    print(f"  {repr(val):25s}: {cnt:,}")

print("\n5. promo_code value_counts:")
print(orders["promo_code"].value_counts(dropna=False))

# Timestamp patterns
def ts_pattern(s):
    if pd.isna(s):
        return "NULL"
    s = str(s)
    if s.endswith("Z"):
        return "ISO_Z (e.g. ...T...Z)"
    if re.search(r"[+-]\d{2}:\d{2}$", s):
        return "ISO_OFFSET"
    if "T" in s:
        return "ISO_T_NO_TZ"
    if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", s):
        return "YYYY-MM-DD HH:MM:SS"
    if re.match(r"^\d{2}-\d{2}-\d{4}", s):
        return "DD-MM-YYYY..."
    if re.match(r"^\d{2}/\d{2}/\d{4}", s):
        return "DD/MM/YYYY..."
    return f"OTHER: {s[:25]}"

print("\n6. Timestamp patterns x source_system:")
orders["_ts_pat"] = orders["created_at"].map(ts_pattern)
print(pd.crosstab(orders["source_system"].fillna("NULL"), orders["_ts_pat"], margins=True))

print("\n   Sample created_at per pattern:")
for pat in orders["_ts_pat"].unique():
    print(f"   {pat}: {orders.loc[orders['_ts_pat'] == pat, 'created_at'].head(3).tolist()}")

# Duplicates breakdown
print("\n7. Duplicates breakdown:")
exact_dups = orders.duplicated(subset=[c for c in orders.columns if not c.startswith("_")], keep="first")
print(f"   Exact full-row duplicate rows (keep=first): {exact_dups.sum():,}")
print(f"   Unique order_ids: {orders['order_id'].nunique():,}")
print(f"   Total raw rows: {len(orders):,}")

# Duplicate order_id + status
dup_id_status = orders.duplicated(subset=["order_id", "status"], keep="first")
print(f"   Duplicate (order_id, status) rows (keep=first): {dup_id_status.sum():,}")
print(f"   Rows dup on (order_id, status) but NOT exact full row: {(dup_id_status & ~exact_dups).sum():,}")
if (dup_id_status & ~exact_dups).sum() > 0:
    sample_ids = orders.loc[dup_id_status & ~exact_dups, "order_id"].head(5).tolist()
    print("   Sample non-exact (order_id, status) dups:")
    print(orders[orders["order_id"].isin(sample_ids)].sort_values(["order_id", "status"]).drop(columns=["_ts_pat"]).to_string())

# Exact dups by status & is_test
print("\n   Exact full-row duplicates by status:")
print(orders.loc[exact_dups, "status"].value_counts(dropna=False))
print("\n   Exact full-row duplicates by is_test:")
print(orders.loc[exact_dups, "is_test"].value_counts(dropna=False))

# Refunds analysis
print("\n8. Refunds & numeric ranges:")
for st in orders["status"].dropna().unique():
    sub = orders[orders["status"] == st]
    print(f"   Status={st}: n={len(sub):,}, gmv min/max=({sub['gmv'].min()}, {sub['gmv'].max()}), discount min/max=({sub['discount'].min()}, {sub['discount'].max()}), delivery_fee min/max=({sub['delivery_fee'].min()}, {sub['delivery_fee'].max()}), delivered_min nulls={sub['delivered_minutes'].isna().sum():,}")

# Check refund order_id linkage
ref_ids = set(orders.loc[orders["status"] == "REFUNDED", "order_id"])
del_ids = set(orders.loc[orders["status"] == "DELIVERED", "order_id"])
other_ids = set(orders.loc[~orders["status"].isin(["DELIVERED", "REFUNDED"]), "order_id"])
print(f"\n   Unique REFUNDED order_ids: {len(ref_ids):,}")
print(f"   REFUNDED order_ids matching a DELIVERED order: {len(ref_ids & del_ids):,}")
print(f"   REFUNDED order_ids NOT matching DELIVERED: {len(ref_ids - del_ids):,}")
print(f"   REFUNDED order_ids matching other status: {len(ref_ids & other_ids):,}")
print(f"   Check gmv<0 rows: {(orders['gmv'] < 0).sum():,} (statuses: {orders.loc[orders['gmv'] < 0, 'status'].value_counts().to_dict()})")
print(f"   Check gmv==0 rows: {(orders['gmv'] == 0).sum():,}")

# Sample refund pair
sample_ref = list(ref_ids & del_ids)[:3]
if sample_ref:
    print("\n   Sample DELIVERED + REFUNDED pairs:")
    print(orders[orders["order_id"].isin(sample_ref)].sort_values(["order_id", "status"]).drop(columns=["_ts_pat"]).to_string())

# Referential integrity
print("\n9. Referential integrity:")
print("   order customer_ids not in customers:", (~orders["customer_id"].isin(customers["customer_id"])).sum())
print("   order customer_ids not in experiment_assignment:", (~orders["customer_id"].isin(exp["customer_id"])).sum())
print("   order store_ids not in stores:", (~orders["store_id"].isin(stores["store_id"])).sum())
print("   order rider_ids not in riders:", (~orders["rider_id"].isin(riders["rider_id"])).sum())
print("   customers unique:", customers["customer_id"].nunique(), "rows:", len(customers))
print("   experiment_assignment unique:", exp["customer_id"].nunique(), "rows:", len(exp))
print("   experiment_group counts:\n", exp["experiment_group"].value_counts(dropna=False))
print("   assigned_at counts:\n", exp["assigned_at"].value_counts(dropna=False))

# Test orders inspection
print("\n10. Test orders inspection:")
t_orders = orders[orders["is_test"] == True]
print(f"   is_test==True rows: {len(t_orders):,}")
print("   by status:", t_orders["status"].value_counts(dropna=False).to_dict())
print("   by source_system:", t_orders["source_system"].value_counts(dropna=False).to_dict())
# Check if any non-test rows look like test orders
non_test_ids = orders[orders["is_test"] == False]
for col in ["order_id", "customer_id", "store_id", "rider_id", "promo_code"]:
    hits = non_test_ids[col].fillna("").str.contains("test|dummy|demo|qa", case=False, regex=True).sum()
    if hits > 0:
        print(f"   WARNING: non-test {col} matching test/dummy/demo/qa: {hits}")
        print(non_test_ids.loc[non_test_ids[col].fillna("").str.contains("test|dummy|demo|qa", case=False, regex=True), col].unique()[:10])
print("   customers city value_counts:", customers["city"].value_counts(dropna=False).to_dict())
print("   customers signup_date min/max:", customers["signup_date"].min(), customers["signup_date"].max())
print("   stores night_enabled counts:", stores.groupby(["city", "night_enabled"]).size().to_dict())

# Numeric sanity
print("\n11. Numeric sanity (DELIVERED, non-test, deduped):")
d = orders[(orders["status"] == "DELIVERED") & (orders["is_test"] == False)].drop_duplicates(subset=[c for c in orders.columns if not c.startswith("_")])
for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
    print(f"   {col}: min={d[col].min()}, p50={d[col].median()}, p99={d[col].quantile(0.99)}, max={d[col].max()}, nulls={d[col].isna().sum()}")
print(f"   discount > gmv: {(d['discount'] > d['gmv']).sum()}")
print(f"   delivered_minutes <= 0: {(d['delivered_minutes'] <= 0).sum()}")
print(f"   promised_minutes value_counts: {d['promised_minutes'].value_counts(dropna=False).to_dict()}")
print(f"   delivery_fee value_counts: {d['delivery_fee'].value_counts(dropna=False).to_dict()}")
print(f"   orders from non-night-enabled stores check will run after TZ conversion.")
