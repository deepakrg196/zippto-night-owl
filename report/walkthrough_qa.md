# Zippto Night Owl — Live Walkthrough Prep (3 Core Questions)

Be ready to answer these 3 questions clearly and confidently in ~60 seconds each:

---

### 1. Walk me through one cleaning decision you made.
> **Two high-impact traps we caught:**
> 1. **Duplicates (`3,702` vs `1,133`):** Running `drop_duplicates()` raw only removes **1,133** exact duplicate rows. After converting `legacy_pos` UTC timestamps to IST (`+5h 30m`) and standardizing 13 city spellings → 4 cities, **2,569 more duplicates** surfaced with the exact same `order_id` and business values (differing only in `source_system`, timestamp format, or city casing/spelling). True duplicates removed = **3,702**.
> 2. **Refund timestamps (`-R` suffix):** Every one of the **10,005** clean `REFUNDED` rows has a `-R` suffix and is timestamped **6 hours after** its parent `DELIVERED` order. Classifying refunds on their own timestamp falsely labels **1,251** daytime refunds from non-night stores and **1,461** pre-launch refunds as "night" refunds. Stripping `-R` and joining refunds back to the parent `DELIVERED` order matched **100%** (10,005 / 10,005) cleanly.

---

### 2. How did you compute contribution margin?
> Using `cost_sheet.json` and `cost_rider_by_hour.csv`:
> - `Net Revenue = 0.22 × (GMV − Discount) + Delivery Fee`
> - Subtract **hourly rider cost** (`₹58` for `00–03`, `₹42` for `04–05` & `22–23`, `₹34` for `06–21`) and **₹7 packaging**.
> - **Pre-store CM:** Night = **+₹48.71/order** vs Day = **+₹97.17/order**.
> - Subtract **₹2,300/store-night** across a complete **spine of 16 night-enabled stores × 56 nights = 896 store-nights = ₹20,60,800** (including checking for zero-order nights; found **0** in this period).
> - Dividing across `29,343` night orders adds **−₹70.23/order**, giving **−₹21.52/order** net night CM (vs **+₹97.17/order** day). Every city is negative overall (**Hyderabad worst at −₹52.14/order**), and only **1 store (`SBEN01`)** crosses break-even (**+₹0.25/order** at 46.2 orders/night).
> - *Sensitivity:* If 22% of refunded GMV is also deducted from goods margin, Night CM/order drops to **−₹24.36**.

---

### 3. Could the experiment result be wrong?
> Yes — here are the **5 honest threats** I checked and still watch:
> 1. **Novelty decay (biggest finding!):** The headline **+14.85%** lift is an 8-week average, but weekly lift decayed steadily from **+36.6% (W9)** to **+7.5% (W15, p=0.062)** and **−0.03% (W16, p=0.994)**. Extrapolating the 8-week average would badly mislead the CFO.
> 2. **Minor covariate imbalance on signup tenure:** SRM passes (`p = 0.339`), city balance passes (`p = 0.493`), and pre-launch A/A orders/GMV pass (`p = 0.826` / `0.534`), *but* treatment users signed up **2.95 days later** (`p = 0.0088`). That's tiny (1.1%), and pre-launch spend matches, so it's unlikely to flip the negative margin conclusion.
> 3. **SUTVA / rider-pool spillover:** Both arms share the same store riders; a surge from free-delivery orders in Weeks 9–10 could slightly affect control delivery times. On-time % is essentially flat (`80.36%` vs `80.26%`, `p = 0.823`), so spillover looks negligible.
> 4. **AOV selection bias:** AOV is conditional on placing a night order (not ITT), though conversion was nearly identical (`21.53%` vs `21.18%`, `p = 0.377`) and AOV barely moved (`+₹0.99`, `p = 0.707`).
> 5. **Unit of analysis:** We computed variance at the **customer level** (`n = 42,000`), avoiding inflated order-level p-values. Even if the steady-state lift were modestly positive, waiving ₹25/order still cuts CM/order by **−₹24.73** — so the business decision ("stop blanket free delivery") is highly robust.
