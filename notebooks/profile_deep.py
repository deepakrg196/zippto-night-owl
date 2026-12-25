from pathlib import Path
import pandas as pd

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
orders = pd.read_csv(RAW / "orders.csv", dtype={"order_id": str, "customer_id": str, "store_id": str, "rider_id": str, "city": str, "created_at": str, "source_system": str, "status": str, "promo_code": str})
stores = pd.read_csv(RAW / "stores.csv")
customers = pd.read_csv(RAW / "customers.csv")
riders = pd.read_csv(RAW / "riders.csv")

# Inspect REFUNDED order_ids
ref = orders[orders["status"] == "REFUNDED"]
print("=== REFUNDED sample rows ===")
print(ref.head(10).to_string())
print("\nREFUNDED order_id suffix/prefix check:")
print("  Ends with '-R':", ref["order_id"].str.endswith("-R").sum())
print("  Starts with 'R':", ref["order_id"].str.startswith("R").sum())
print("  Sample stripped base ids matching DELIVERED:")
base_ids = ref["order_id"].str.replace(r"-R.*$|_R.*$|^R", "", regex=True)
del_ids = set(orders.loc[orders["status"] == "DELIVERED", "order_id"])
print("  Matches after stripping -R/_R/^R:", base_ids.isin(del_ids).sum(), "of", len(ref))
print("  Unique stripped matches:", base_ids[base_ids.isin(del_ids)].nunique())

# Compare one matched pair
m_mask = base_ids.isin(del_ids)
if m_mask.any():
    sample_r = ref.loc[m_mask, "order_id"].head(3).tolist()
    sample_b = [x.replace("-R", "").replace("_R", "") for x in sample_r]
    print("\nSample refund + base delivered pair:")
    print(orders[orders["order_id"].isin(sample_r + sample_b)].sort_values("order_id").to_string())

# Also check if any REFUNDED row is matched to CANCELLED
can_ids = set(orders.loc[orders["status"] == "CANCELLED", "order_id"])
print("  Matches to CANCELLED after stripping:", base_ids.isin(can_ids).sum())

# Normalize city & timestamp
CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}
orders["city_clean"] = orders["city"].str.strip().str.lower().map(CITY_MAP)
print("\nUnmapped cities:", orders["city_clean"].isna().sum())

# Parse timestamps to IST
is_utc = orders["source_system"] == "legacy_pos"
ts_utc = pd.to_datetime(orders.loc[is_utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist = pd.to_datetime(orders.loc[~is_utc, "created_at"])
orders["created_at_ist"] = pd.NaT
orders.loc[is_utc, "created_at_ist"] = ts_utc
orders.loc[~is_utc, "created_at_ist"] = ts_ist

print("\n=== Date range (IST) ===")
print("Min IST:", orders["created_at_ist"].min())
print("Max IST:", orders["created_at_ist"].max())
print("Date count:", orders["created_at_ist"].dt.date.nunique())
launch = pd.Timestamp("2026-09-28 00:00:00")
post_dates = sorted(orders.loc[orders["created_at_ist"] >= launch, "created_at_ist"].dt.date.unique())
print(f"Dates since launch (2026-09-28): {len(post_dates)} days ({post_dates[0]} to {post_dates[-1]})")
print(f"Pre-launch dates: {orders.loc[orders['created_at_ist'] < launch, 'created_at_ist'].dt.date.nunique()} days")

# Check duplicates after normalizing city & timestamp
key_cols = ["order_id", "customer_id", "store_id", "rider_id", "city_clean", "created_at_ist", "status", "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"]
norm_dups = orders.duplicated(subset=key_cols, keep="first")
id_dups = orders.duplicated(subset=["order_id"], keep="first")
id_st_dups = orders.duplicated(subset=["order_id", "status"], keep="first")
print("\n=== Duplicate check AFTER normalizing city & IST timestamp ===")
print(f"Total raw rows: {len(orders):,}")
print(f"Normalized duplicates (all fields except source_system): {norm_dups.sum():,}")
print(f"Duplicate order_id rows: {id_dups.sum():,}")
print(f"Duplicate (order_id, status) rows: {id_st_dups.sum():,}")
print(f"Diff (id_dups - norm_dups): {(id_dups & ~norm_dups).sum():,}")
if (id_dups & ~norm_dups).sum() > 0:
    sids = orders.loc[id_dups & ~norm_dups, "order_id"].head(5).tolist()
    print("Disagreeing rows on same order_id:")
    print(orders[orders["order_id"].isin(sids)].sort_values("order_id").to_string())

# Breakdown of normalized dups by status & is_test
print("\nNormalized dups by status:", orders.loc[norm_dups, "status"].value_counts().to_dict())
print("Normalized dups by is_test:", orders.loc[norm_dups, "is_test"].value_counts().to_dict())
print("Normalized dups where is_test==False, by status:", orders.loc[norm_dups & (~orders["is_test"]), "status"].value_counts().to_dict())

# Check city consistency with stores/customers/riders
ded = orders.drop_duplicates(subset=["order_id"], keep="first").copy()
ded = ded.merge(stores, on="store_id", suffixes=("", "_store"))
ded = ded.merge(riders, on="rider_id", suffixes=("", "_rider"))
ded_nt = ded[~ded["is_test"]].copy()
ded_nt = ded_nt.merge(customers[["customer_id", "city"]].rename(columns={"city": "city_cust"}), on="customer_id", how="left")
print("\n=== Cross-table city mismatches (non-test, deduped) ===")
print("city_clean != city_store:", (ded_nt["city_clean"] != ded_nt["city_store"]).sum())
print("city_clean != city_rider:", (ded_nt["city_clean"] != ded_nt["city_rider"]).sum())
print("city_clean != city_cust:", (ded_nt["city_clean"] != ded_nt["city_cust"]).sum())

# Check night orders vs night_enabled stores
ded_nt["hour"] = ded_nt["created_at_ist"].dt.hour
ded_nt["is_night"] = ded_nt["hour"].between(0, 3)
print("\n=== Night orders (00:00-03:59 IST) x night_enabled ===")
print(pd.crosstab(ded_nt["status"], [ded_nt["is_night"], ded_nt["night_enabled"]], margins=True))
print("\n=== Night orders pre-launch vs post-launch ===")
ded_nt["since_launch"] = ded_nt["created_at_ist"] >= launch
print(pd.crosstab([ded_nt["since_launch"], ded_nt["status"]], ded_nt["is_night"], margins=True))

# Check UTC rows that flipped across 00:00-04:00 or launch boundary
raw_hour = pd.to_datetime(orders.loc[is_utc, "created_at"].str.replace("Z", "", regex=False)).dt.hour
ist_hour = orders.loc[is_utc, "created_at_ist"].dt.hour
flipped_night = (raw_hour.between(0, 3) != ist_hour.between(0, 3)).sum()
raw_launch = pd.to_datetime(orders.loc[is_utc, "created_at"].str.replace("Z", "", regex=False)) >= launch
ist_launch = orders.loc[is_utc, "created_at_ist"] >= launch
print(f"\n=== UTC->IST Boundary Impact (all legacy_pos raw rows={is_utc.sum():,}) ===")
print(f"Rows that flip night/day classification: {flipped_night:,}")
print(f"Rows that flip pre/post launch (2026-09-28): {(raw_launch != ist_launch).sum():,}")
