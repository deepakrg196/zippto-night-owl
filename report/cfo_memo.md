# CFO Memo — Zippto Night Owl Scaling & Free-Delivery Decision

**TO:** Chief Financial Officer, Zippto  
**FROM:** Data Analyst (Gen AI)  
**DATE:** 25 December 2026  
**SUBJECT:** Stop Night Free-Delivery Subsidy; Consolidate Hyderabad & Gurugram Dark Stores

---

### Decision
**Do NOT scale Night Owl nationally as currently configured, and END the free-delivery promotion immediately.** Instead, execute a **selective operating model**: retain Bengaluru and Mumbai night stores (charging the ₹25 delivery fee), while consolidating or pausing Hyderabad and Gurugram night operations (which generate **83.8% of total night losses**).

---

### 3 Pieces of Evidence

1. **Night delivery is margin-negative in every city (−₹21.52/order; −₹6.32L over Weeks 9–16), driven by fixed store-cost dilution.**  
   Day orders earn **+₹97.17/order**, while night orders earn **+₹48.71/order before store fixed costs** (higher ₹58 rider cost vs ₹34 day, and smaller ₹475 AOV vs ₹575 day). Spreading the **₹2,300/store-night** fixed cost across 16 night-enabled stores over 56 nights (**₹20.61L total**) requires **~47 orders/store-night** to break even:
   - **Bengaluru:** 45.0 orders/night → **−₹1.77/order** (−₹18K total; store `SBEN01` is already profitable at **+₹0.25/order**)
   - **Mumbai:** 40.1 orders/night → **−₹9.41/order** (−₹84K total)
   - **Gurugram:** 23.4 orders/night → **−₹50.65/order** (−₹2.65L total)
   - **Hyderabad:** 22.6 orders/night → **−₹52.14/order** (−₹2.64L total)

2. **The free-delivery experiment looks positive on average (+14.85% orders/user), but completely decays to zero by Week 16 while destroying margin.**  
   Across 42,000 randomized users (SRM `p = 0.339`, pre-launch A/A `p = 0.826`), waiving the ₹25 delivery fee yielded:
   - **Zero conversion lift** (21.53% vs 21.18%, `p = 0.377`) and **zero AOV lift** (₹475.54 vs ₹474.54, `p = 0.707`).
   - **Severe novelty decay:** lift fell from **+36.6% (Week 9)** to **+7.5% (Week 15, `p = 0.062`)** and **−0.03% (Week 16, `p = 0.994`)**.
   - **−₹24.73/order margin destruction** (−₹12.48/assigned user pre-store CM, `p = 4.1e-48`). Even total company CM (day + night) fell **−₹7.47/user** (`p = 0.020`).

3. **Demand is sticky among existing users (85.7% repeat), with strong SLAs (80.3% on-time) and no daytime halo to justify subsidizing losses.**  
   Night customers reorder heavily without subsidies, and night on-time % beats day (80.3% vs 66.6%), though refund rates are higher (2.72% vs 1.81% of GMV). Importantly, **night adoption produces no significant daytime lift** (DiD: −0.053 day orders/user, `p = 0.089`; experiment check: +0.033, `p = 0.275`).

---

### Key Risks & Next Steps
- **Consolidation churn / SLA risk:** Cutting Hyderabad/Gurugram from 4→2 dark stores per city doubles density toward break-even (~45 orders/night) but could increase delivery radius and erode the 80.3% on-time SLA. *Mitigation:* monitor `delivered_minutes` and refund rate for 2 weeks during transition.
- **Residual subsidy shock:** Removing free delivery from the 21,098 treatment users may temporarily reduce frequency. *Mitigation:* sunset via a **₹599 minimum-order-value (MOV) threshold** or small-basket fee test rather than blanket free delivery.
- **Demand plateau / downward drift:** Night orders softened from 3,946 (W9) to 3,538 (W16); our forecast projects **3,281–3,436 orders/week** (W17–W20) without new acquisition. *Mitigation:* require 50+ orders/store-night gate before reopening paused stores or expanding to new cities.
