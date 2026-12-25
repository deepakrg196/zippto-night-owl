# Zippto Night Owl — Complete Analytics Report

**Dataset:** `zippto_night_owl_v1.1.zip` (16 weeks: 3 Aug 2026 – 22 Nov 2026 IST; night launch Week 9: 28 Sep 2026 00:00 IST)  
**Code & SQL:** `sql/01_clean.sql`, `sql/02_questions.sql`, `notebooks/clean_data.py`, `notebooks/run_analysis.py` · **SQL Parity:** All Q1–Q9 & Q12 queries executed and verified via SQLite against Python results (exact match to 2–4 decimals).

---

## M1. Data Quality Audit (Before vs After)

| # | Issue | Detection Rule | Rows Affected | Fix Applied | Count Before → After |
|---|---|---|---:|---|---|
| 1 | Mixed UTC & IST timestamps | `source_system = 'legacy_pos'` (100% match to trailing `Z` ISO timestamps) | **102,224** raw | Converted UTC → IST (`+5h 30m`) **before** computing hour-of-day, night/day flag, and Week 9 launch cutoff. This flipped **17,710** rows across the `00:00–04:00` boundary and **201** rows across `2026-09-28 00:00 IST`. | 102,224 UTC → 0 UTC (all IST) |
| 2 | City spelling inconsistencies | 13 distinct raw values (e.g., `bengaluru `, `Bangalore`, `BLR`, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `hyderabad `, `Hyd`) | **102,359** raw | Trimmed, lowercased, and mapped to 4 canonical cities (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). Verified 0 unmapped and 0 mismatches against `stores.csv`, `riders.csv`, and `customers.csv`. | 13 spellings → 4 cities |
| 3 | Duplicate order rows | Only **1,133** exact full-row dupes exist raw; **3,702** true duplicates appear once city & UTC→IST timestamps are normalized (identical on all business columns except `source_system`). | **3,702** removed | Deduplicated on `order_id` **after** normalization (deterministically preferring `app` over `legacy_pos`). Breakdown: 3,477 `DELIVERED`, 123 `REFUNDED`, 102 `CANCELLED` (17 also `is_test=True`). | 340,249 → 336,547 |
| 4 | Test orders | `is_test = TRUE` (exact match to 917 orders whose `customer_id` is absent from `customers.csv` & `experiment_assignment.csv`, including `gmv=₹1.0` test rows) | **917** raw (**900** post-dedupe) | Removed all `is_test = TRUE` rows. | 336,547 → 335,647 |
| 5 | Negative refund rows | `status = 'REFUNDED'`, negative `gmv`, `order_id` ends in `-R` (`O0161157-R`), timestamped **6h after** the parent order! | **10,128** raw (**10,005** clean) | Stripped `-R` suffix and aggregated refunds linked to parent `DELIVERED` `order_id` (100% matched: 10,005/10,005). Prevented misclassifying daytime order refunds recorded after midnight as night refunds. | 335,647 → 325,642 |
| 6 | Cancelled orders | `status = 'CANCELLED'`, null `delivered_minutes` | **8,793** raw (**8,661** clean) | Excluded non-delivered orders. | 325,642 → **316,981 DELIVERED** |

**Exact reconciliation check:** `340,249 − 3,702 − 900 − 10,005 − 8,661 = 316,981` cleaned delivered orders (143,255 pre-launch Weeks 1–8; 173,726 since launch Weeks 9–16: 29,343 Night / 144,383 Day).

![Data Cleaning Funnel](figures/fig1_dq_funnel.png)

---

## M2. Unit Economics (Since Launch: Weeks 9–16)

Formula (`cost_sheet.json` + `cost_rider_by_hour.csv`):  
`Net Revenue = 0.22 × (GMV − Discount) + Delivery Fee`  
`CM / Order = Net Revenue − Rider Cost(hour) − ₹7 Packaging − (Night Store Cost / Night Orders)`  
Night store cost = **16 night-enabled stores × 56 nights × ₹2,300 = ₹20,60,800** (checked via complete store-night spine; **0 zero-order store-nights**).

### Night vs Day Waterfall (₹ / Order)
| Metric | Night (`00–03 IST`) | Day (`04–23 IST`) |
|---|---:|---:|
| Delivered Orders | 29,343 | 144,383 |
| GMV (AOV) | ₹475.08 | ₹575.30 |
| Discount | −₹10.84 | −₹11.73 |
| Goods Margin (22% × (GMV−Disc)) | ₹102.13 | ₹123.99 |
| Delivery Fee | ₹11.58 | ₹15.00 |
| **Net Revenue** | **₹113.71** | **₹138.99** |
| Rider Cost | −₹58.00 | −₹34.81 |
| Packaging Cost | −₹7.00 | −₹7.00 |
| **CM before Store Cost** | **+₹48.71** | **+₹97.17** |
| Night Store Cost (₹20,60,800 / 29,343) | −₹70.23 | ₹0.00 |
| **Contribution Margin / Order** | **−₹21.52** | **+₹97.17** |

*(Sensitivity: deducting 22% of refunded GMV shifts Night CM/order to **−₹24.36** and Day to **+₹94.88**.)*

![Contribution Margin Waterfall](figures/fig2_unit_econ_waterfall.png)

### By Hour Band (Since Launch)
| Hour Band | Orders | AOV (₹) | Net Rev (₹) | Rider (₹) | Store (₹) | CM / Order (₹) | On-Time % | Refund % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 00–03 (Night) | 29,343 | 475.08 | 113.71 | 58.00 | 70.23 | **−21.52** | 80.31% | 2.72% |
| 06–11 (Morning) | 30,545 | 573.51 | 138.61 | 34.00 | 0.00 | **+97.61** | 66.46% | 1.88% |
| 12–17 (Afternoon) | 49,634 | 577.25 | 139.42 | 34.00 | 0.00 | **+98.42** | 66.91% | 1.79% |
| 18–21 (Evening) | 49,548 | 574.40 | 138.77 | 34.00 | 0.00 | **+97.77** | 66.11% | 1.78% |
| 22–23 (Late Night) | 14,656 | 575.48 | 139.02 | 42.00 | 0.00 | **+90.02** | 67.34% | 1.85% |

*(Note: No delivered orders occur in hours 04–05 IST.)*

### Night Unit Economics by City (Worst First)
| City | Night Orders | Orders / Store-Night | CM pre-store / Order | Store Cost / Order | **CM / Order** | Break-Even Orders/Store-Night | Total 8w Night CM |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Hyderabad** | 5,061 | 22.59 | +₹49.65 | ₹101.80 | **−₹52.14** | 46.3 | −₹2,63,896 |
| **Gurugram** | 5,239 | 23.39 | +₹47.68 | ₹98.34 | **−₹50.65** | 48.2 | −₹2,65,380 |
| **Mumbai** | 8,973 | 40.06 | +₹48.01 | ₹57.42 | **−₹9.41** | 47.9 | −₹84,422 |
| **Bengaluru** | 10,070 | 44.96 | +₹49.39 | ₹51.16 | **−₹1.77** | 46.6 | −₹17,816 |

### City × Hour Band Contribution Margin (₹ / Order, Since Launch)
| City | 00–03 (Night) | 06–11 (Morning) | 12–17 (Afternoon) | 18–21 (Evening) | 22–23 (Late Night) |
|---|---:|---:|---:|---:|---:|
| Bengaluru | **−₹1.77** | +₹97.70 | +₹98.93 | +₹97.02 | +₹88.85 |
| Mumbai | **−₹9.41** | +₹97.62 | +₹97.93 | +₹98.07 | +₹90.41 |
| Gurugram | **−₹50.65** | +₹98.12 | +₹98.86 | +₹98.25 | +₹90.26 |
| Hyderabad | **−₹52.14** | +₹96.94 | +₹97.84 | +₹98.24 | +₹91.37 |

**Conclusion:** Night orders are **NOT margin-positive overall (−₹21.52/order, −₹6,31,514 total)**, and all 4 cities are currently negative. **One individual store (`SBEN01` in Bengaluru)** crossed break-even at **+₹0.25/order** (`+₹636.62` total, 46.21 orders/night).

![Store-Level Night CM](figures/fig3_store_cm.png)

---

## M3. The 12 Business Questions — Answer Table

Full executable DuckDB queries are in `sql/02_questions.sql`.

| # | Question | Exact Answer | Core SQL Query |
|---|---|---|---|
| 1 | Delivered orders (all 16 weeks, cleaned) | **316,981** | `SELECT COUNT(*) FROM orders_clean;` |
| 2 | Net GMV by city since launch (ranked) | **1. Bengaluru:** ₹3,21,23,771.74<br>**2. Mumbai:** ₹2,91,64,027.49<br>**3. Gurugram:** ₹1,70,17,372.66<br>**4. Hyderabad:** ₹1,68,15,852.52 | `SELECT RANK() OVER (ORDER BY SUM(net_gmv) DESC), city, SUM(net_gmv) FROM orders_clean WHERE since_launch GROUP BY city ORDER BY 3 DESC;` |
| 3 | Night share of orders since launch | **16.89%** (29,343 / 173,726) | `SELECT ROUND(100.0 * AVG(CASE WHEN is_night THEN 1 ELSE 0 END), 2) FROM orders_clean WHERE since_launch;` |
| 4 | AOV (GMV) since launch | **Night:** ₹475.08 · **Day:** ₹575.30 | `SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END, ROUND(AVG(gmv), 2) FROM orders_clean WHERE since_launch GROUP BY 1;` |
| 5 | On-time % (≤ promised) since launch | **Night:** 80.31% · **Day:** 66.58% *(strict `<`: 71.66% / 55.62%)* | `SELECT period, ROUND(100.0 * AVG((delivered_minutes <= promised_minutes)::INT), 2) FROM orders_clean WHERE since_launch GROUP BY 1;` |
| 6 | CM / order since launch (incl. zero-order store-nights) | **Night:** −₹21.52 · **Day:** +₹97.17 | `SELECT o.is_night, (SUM(o.cm_before_store) - CASE WHEN o.is_night THEN MAX(nc.total_store_cost) ELSE 0 END)/COUNT(*) FROM orders_clean o CROSS JOIN night_cost nc WHERE o.since_launch GROUP BY 1;` |
| 7 | City with most negative CM / night order | **Hyderabad (−₹52.14 / order)** | `SELECT o.city, (SUM(o.cm_before_store)-MAX(c.total_store_cost))/COUNT(*) AS cm FROM orders_clean o JOIN city_store_cost c ON o.city=c.city WHERE o.since_launch AND o.is_night GROUP BY 1 ORDER BY 2 ASC;` |
| 8 | Night repeat rate (≥2 night orders) | **85.72%** (7,687 / 8,968) | `WITH cn AS (SELECT customer_id, COUNT(*) n FROM orders_clean WHERE since_launch AND is_night GROUP BY 1) SELECT ROUND(100.0*AVG((n>=2)::INT), 2) FROM cn;` |
| 9 | Refund rate (refunded GMV / GMV) | **Night:** 2.72% · **Day:** 1.81% *(by count: 4.62% / 2.99%)* | `SELECT period, ROUND(100.0 * SUM(ABS(refund_gmv)) / SUM(gmv), 2) FROM orders_clean WHERE since_launch GROUP BY 1;` |
| 10 | Duplicate order rows removed | **3,702** *(normalized on `order_id`; raw exact: 1,133)* | `SELECT (SELECT COUNT(*) FROM normalized_orders) - (SELECT COUNT(*) FROM deduped_orders);` |
| 11 | Raw rows stamped in UTC | **102,224** | `SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z' OR source_system = 'legacy_pos';` |
| 12 | Experiment night orders / assigned user & % lift | **Free delivery:** 0.7467 (15,754 / 21,098)<br>**Control:** 0.6501 (13,589 / 20,902)<br>**Lift:** **+14.85%** | `SELECT e.experiment_group, AVG(COALESCE(u.night_orders, 0)) FROM experiment_assignment e LEFT JOIN user_night u USING(customer_id) GROUP BY 1;` |

---

## M4. Experiment Readout — Free Delivery vs Control

### Randomization & Validity Checks
- **Sample Ratio Mismatch (SRM):** `21,098` (50.23%) vs `20,902` (49.77%), `χ² = 0.915`, **`p = 0.339`** ✅ Pass.
- **Treatment Fidelity:** 100.0% — all `control` night orders paid `₹25.00`, all `free_delivery` night orders paid `₹0.00`.
- **City Balance:** `χ² = 2.406`, `df = 3`, **`p = 0.493`** ✅ Pass.
- **Pre-Launch A/A (Weeks 1–8):** orders/user `3.4076` vs `3.4141` (`p = 0.826`), GMV/user (`p = 0.534`) ✅ Pass.
- **Signup Tenure:** `253.62` vs `256.57` days (`−2.95 days`, `p = 0.0088`) — minor 1.1% difference likely due to chance across 42k users; pre-launch purchasing behavior is completely balanced.

### Treatment Effects (Customer-Level ITT, Welch's t / Two-Proportion z)
| Metric | Free Delivery | Control | Diff [95% CI] | % Lift | p-value |
|---|---:|---:|---|---:|---:|
| Night Conversion (%) | 21.53% | 21.18% | +0.35 pp [−0.43, +1.14] | +1.67% | 0.377 |
| Night Orders / User | 0.7467 | 0.6501 | +0.0966 [+0.0670, +0.1262] | **+14.85%** | 1.64e-10 |
| Night GMV / User (₹) | 355.09 | 308.51 | +46.57 [+32.03, +61.11] | +15.10% | 3.44e-10 |
| **Night CM pre-store / User (₹)** | **27.82** | **40.30** | **−12.48 [−14.16, −10.80]** | **−30.96%** | **4.11e-48** |
| Night AOV (cond., ₹) | 475.54 | 474.54 | +0.99 [−4.19, +6.18] | +0.21% | 0.707 |
| Night Orders / Converter (cond.) | 3.4685 | 3.0703 | +0.3982 [+0.3291, +0.4673] | +12.97% | 1.37e-29 |
| Day Orders / User (guardrail) | 3.4539 | 3.4213 | +0.0326 [−0.0260, +0.0912] | +0.95% | 0.275 |
| Total CM pre-store / User (₹) | 364.37 | 371.84 | −7.47 [−13.77, −1.16] | −2.01% | 0.020 |
| Night On-Time % (guardrail) | 80.36% | 80.26% | +0.10 pp [−0.81, +1.02] | — | 0.823 |
| Night Refund Count % (guardrail) | 4.68% | 4.56% | +0.13 pp [−0.35, +0.61] | — | 0.599 |

### Novelty Effect Check (Weeks 9–16)
| Week | Free Delivery OPU | Control OPU | Lift % [95% CI] | p-value |
|---:|---:|---:|---:|---:|
| 9 | 0.1084 | 0.0794 | **+36.57%** [+28.0, +45.1] | <0.0001 |
| 10 | 0.1003 | 0.0789 | **+27.19%** [+18.9, +35.5] | <0.0001 |
| 11 | 0.0954 | 0.0851 | +12.05% [+4.3, +19.8] | 0.0023 |
| 12 | 0.0904 | 0.0790 | +14.42% [+6.5, +22.4] | 0.0004 |
| 13 | 0.0883 | 0.0801 | +10.19% [+2.3, +18.1] | 0.0112 |
| 14 | 0.0917 | 0.0815 | +12.51% [+4.7, +20.3] | 0.0017 |
| 15 | 0.0880 | 0.0819 | +7.47% [−0.4, +15.3] | 0.0619 (NS) |
| **16** | **0.0842** | **0.0843** | **−0.03%** [−7.5, +7.4] | **0.9940 (NS)** |

Linear trend: **−4.26 pp/week** — the entire free-delivery lift evaporates completely by Week 16.

![Experiment Novelty Effect](figures/fig4_novelty_decay.png)

### Could the Experiment Result Be Wrong?
1. **Novelty vs true long-run effect:** The 8-week average (+14.85%) hides decay to −0.03% by W16. Long-run steady-state lift may be near zero (or slightly negative after removing subsidy).
2. **Signup tenure imbalance:** Minor −2.95-day (1.1%) difference (`p = 0.0088`), though pre-launch orders (`p = 0.826`) and GMV (`p = 0.534`) match closely.
3. **Rider-pool spillover (SUTVA):** Both arms share store riders; negligible operational impact observed (on-time `80.36%` vs `80.26%`, `p = 0.823`).
4. **AOV selection bias:** AOV is conditional on converting; low conversion delta (`+0.35 pp`, `p = 0.377`) limits bias.
5. **Robustness:** Variance is clustered at the **customer level** (`n = 42,000`). Waiving ₹25/order hits CM/order by **−₹24.73**, so the recommendation to stop blanket free delivery remains robust.

---

## M7. AI Judgment

- **Where AI helped:** Rapidly scaffolding the DuckDB SQL cleaning pipeline, building the Plotly waterfall and Streamlit dashboard layout, running customer-level Welch tests and exact chi-square survival functions without `scipy`, and structuring the CFO memo.
- **How I verified it:** Reconciled exact row counts (`340,249 − 3,702 − 900 − 10,005 − 8,661 = 316,981`), cross-checked city spellings against all three dimension tables (0 mismatches), manually verified refund pairs (`O0161157` + `O0161157-R`), asserted 100% refund linkage and 0 unmatched store/rider keys, and double-checked `treatment fidelity` (`delivery_fee` = ₹0 vs ₹25).
- **One specific place AI (naive first pass) was wrong:** An initial naive approach checks **exact full-row duplicates** (`1,133` rows) and uses raw `created_at` timestamps on `REFUNDED` rows to classify night vs day. Profiling exposed **two major bugs** in that naive logic:
  1. `2,569` additional duplicates share the same `order_id` but differ in `source_system`, UTC vs IST timestamp format, or city spelling (e.g., `O0040010` appearing once in `legacy_pos` UTC and once in `app` IST; `O0244777` as `gurugram` vs `Gurgaon`) — the true count is **3,702**, not 1,133.
  2. Refund rows (`-R` suffix) are timestamped **6 hours after** the parent order — so classifying refunds by their own timestamp misattributes **1,251** daytime refunds from non-night-enabled stores and **1,461** pre-launch refunds as "night" refunds! Linking each `-R` row back to its parent `DELIVERED` order fixes the refund rate cleanly.

---

## Bonus Analyses

1. **Do night users order more during the day too?**  
   - **Difference-in-Differences (Weeks 1–8 vs 9–16):** Night users (`n=8,968`): 3.454 → 3.439 day orders (Δ = −0.015). Non-night users (`n=33,032`): 3.399 → 3.437 (Δ = +0.038). **DiD = −0.053 orders/user [−0.114, +0.008], `p = 0.089`** (not significant).  
   - **Causal cross-check (randomized experiment):** day orders/user +0.0326 [`p = 0.275`] — **no daytime halo and no significant cannibalization.**

2. **4-Week Night Demand Forecast (Weeks 17–20):**  
   - **Backtest MAPE (Weeks 15–16, trained W9–14):** MA(3) = **0.73%** (best), Naive = 2.38%, OLS trend = 3.59%.  
   - **Stabilized run-rate (W12–16):** ~**3,568 orders/week** (~31.9 orders/store-night).  
   - **OLS trend forecast (−51.6 orders/week):** W17 = 3,436 [3,162–3,710], W18 = 3,384 [3,091–3,678], W19 = 3,332 [3,017–3,648], W20 = 3,281 [2,942–3,620].

3. **"Ask the Data" Chat:** Implemented in Tab 6 of `dashboard/app.py` as a transparent, rule/intent-based verified local assistant (zero external API keys, zero hallucination risk, displays the exact SQL query behind every answer).
