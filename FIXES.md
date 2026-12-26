# FIXES.md — Audit Round 2 Fix Log

**Branch:** `fix/audit-round2`
**Base commit:** `eb752d3` (fix/audit-corrections)
**Pipeline verified:** fresh clone + venv + `load_data.py` + `eda.py` → exit 0, 12 charts.

Each item below maps to the MUST FIX / SHOULD FIX list in the second audit.

---

## MUST FIX

### MF1 — Retention denominators, definitions, and follow-up rates

**Status: FIXED**

**What changed:**
- `sql/03_retention.sql` completely rewritten with a single canonical `ret_return_rates` block.
- **Headline metric** is now the follow-up-restricted return rate, not the share of repeaters within 30 days.
  - 30-day rate: 0.6639% (577 / 86,909 customers with >=30 days follow-up; cutoff 2018-07-30).
  - 90-day rate: 1.2973% (978 / 75,387 customers with >=90 days follow-up; cutoff 2018-05-31).
- Distinct-day repeat rate (2.16%, 2,015 / 93,358) reported once for reference.
- All-orders repeat rate (3.0%, 2,801 / 93,358) reported once in a SQL comment.
- Denominator corrected to 93,358 everywhere (was 93,214 in some places).
- Same-day definition (829 cases), <24h definition (853), and all-same-day (786) clarified in SQL comments.
- `ret_by_state` now uses the 90-day follow-up restriction for fair cross-state comparison.
- "Share of repeaters returning within 30 days" framing removed from README and eda.py.

**Evidence:** `eda.py` output — `[ret_return_rates]` row: obs_30d=86,909 returned_30d=577 rate=0.6639% obs_90d=75,387 returned_90d=978 rate=1.2973%.

---

### MF2 — Daily revenue anomaly omits zero-revenue days / incorrect spine

**Status: FIXED**

**What changed:**
- `sql/05_anomalies.sql` `anom_daily_revenue` now starts from `2017-01-05`.
- Pre-2017-01-05 data excluded and reason documented: 9 sparse days with a large calendar gap would inflate std dev and produce misleading thresholds.
- From 2017-01-05: 602 calendar days = 602 revenue days (verified in Python: `missing=0`).
- No zero-revenue days exist in this window — the false claim "1 zero-revenue day" and "85 zero-revenue days included" are removed.
- Z-score count: **12 spikes** (2018-05-08 drops out vs previous 13 because mean and std dev shift slightly with the corrected window).
- Lower Z-threshold documented: mean−2sd = −R$2,908 (negative; drops cannot be Z-score flagged).
- Rolling-median ratio still computed in Python on the SQL output; documented as Python-computed from SQL revenue, not a metric recalculation.
- `anom_summary` uses the same 2017-01-05 start for consistency.

**Evidence:** eda.py output — `Z-score spikes (z>2.0, from 2017-01-05): 12` / `No zero-revenue days in this window.`

---

### MF3 — Duplicated CTEs / Python recalculates metrics / hardcoded numbers

**Status: FIXED**

**What changed:**
- `sql/04_cohort.sql` rewritten with three named blocks (`cohort_sizes`, `cohort_activity`, `cohort_retention`). `cohort_retention` computes `retention_pct = active_customers / cohort_size * 100` in SQL — Python no longer calls `pivot.div(sizes)*100`.
- `first_orders` CTE appears once per named block (required because each is an independent runnable query); comments explain why.
- `eda.py` `run_cohort()` reads `cohort_retention` directly and pivots the already-computed `retention_pct` column — no recalculation.
- Pearson r moved to SQL: `anom_review_stats` block in `05_anomalies.sql` computes Pearson r, mean_score_ontime, mean_score_late, n pairs. `eda.py` reads and prints these values; hardcoded `-0.33` removed.
- All recommendation numbers (rate_30, ret_30, obs_30, rate_90, n_outliers, mean_ontime, mean_late) pulled from SQL query results in `run_recommendations()`.
- Hardcoded customer count `93,214` removed from `eda.py`; SQL cardinality block used instead.

**Evidence:** `eda.py` output — Pearson r printed as `-0.3341` from SQL; recommendation finding strings built from live query values.

---

### MF4 — Seller recommendation contradicted by seller-state evidence

**Status: FIXED (removed)**

**What changed:**
- Recommendation 2 (seller acquisition in BA/PE/RS) removed per the decision: "Remove the seller recommendation. Two recommendations are enough."
- `06_seller_gap.sql` retained for context (the seller gap data is real and correct) but no longer drives a recommendation.
- README has two recommendations only: re-engagement (Rec 1) and delivery SLA (Rec 2, renumbered from Rec 3).

---

### MF5 — Unsupported causal / superlative wording

**Status: FIXED**

**What changed:**
- "Volume drove this" → "Order volume, not spend per order, drove revenue growth" (arithmetic statement).
- "Revenue growth came entirely from order volume" → removed "entirely".
- "supports delivery SLA as the highest-leverage operational metric" → removed; delivery SLA described as "associated with review scores" only.
- "re-engagement is the single largest untapped growth lever" → removed.
- All recommendation targets labelled as hypotheses requiring A/B tests.
- Review score finding labelled "observational association, not causation" throughout.

---

### MF6 — Delivery-delay vs review-score: wrong pair count, hardcoded r

**Status: FIXED**

**What changed:**
- `anom_review_stats` SQL block computes Pearson r in SQL using the population formula `(mean_xy - mean_x*mean_y) / (stddev_x * stddev_y)`. Result: r=−0.3341, n=95,824 pairs (not 95,811 as previously hardcoded).
- `eda.py` reads r and pair count from SQL output; no hardcoded values remain.
- README updated to 95,824 pairs.
- "4.3 on-time vs 2.3 at 31–45 days" corrected: on-time mean = 4.294, 31–45 days bucket mean = 2.296, late mean (after estimated delivery) = 2.567. All three now printed from SQL output with correct labels.

---

### MF7 (round 1 carryover) — Cohort reporting misstates counts

**Status: FIXED**

**What changed:**
- 23 cohorts total; 2 tiny (2016-09, 2016-12 each size=1); 21 mature; 19 have a month-1 observation.
- 2016-10: no month-1 observation (documented in chart title and finding text).
- 2018-08: only month 0, dropped from heatmap by `<= "2018-07"` filter (documented).
- Average month-1 retention = **0.48%** over 19 observed mature cohorts (computed from SQL `retention_pct` column, not Python division).
- "Every mature cohort drops below 1% at month 1" corrected to "All 19 observed mature cohorts drop below 1% at month 1."

---

## SHOULD FIX

### SF8 — Delivery outlier wording 38/282

**Status: FIXED**

"38 outliers, including 21 of the worst 50, share a 2017-09-19 delivery date; 282 delivered orders total were recorded on that date." SQL `likely_cause` label updated to say "38 outliers share this delivery date." README updated to match.

---

### SF9 — Cohort heatmap silently drops 2018-08

**Status: FIXED**

Chart title now explicitly states "2018-08 dropped (month 0 only)." README limitation table updated.

---

### SF10 — EDA output contradicts README on AOV range; 20% bucket is 21%

**Status: FIXED**

- Chart 4 annotates Dec 2016 (1 order at R$19.62) as an outlier; range stated as R$146–R$176 excluding Dec 2016 in both README and eda.py finding.
- Bucket 91–180 days: printed as 20.99% (21%) from SQL output — no hardcoded rounding.

---

### SF11 — November anomaly labels not date-specific

**Status: FIXED**

- 2017-11-24: "High — Black Friday 2017"
- 2017-11-25: "High — Saturday after Black Friday 2017"
- 2017-11-27, 2017-11-28: "High — November seasonal period"

---

### SF12 — load_data.py only checks minimum row counts

**Status: FIXED**

`load_data.py` now uses `EXACT_ROW_COUNTS` and exits with `SystemExit(1)` if any table count mismatches. Exact expected counts: customers=99,441; geolocation=1,000,163; order_items=112,650; order_payments=103,886; order_reviews=99,224; orders=99,441; products=32,951; sellers=3,095; category_translation=71.

---

### SF13 — Review grain audit check incomplete

**Status: PARTIALLY FIXED**

`01_audit.sql` block `5e` checks duplicate `review_id` (814 rows). The limitation table in README now documents: "547 orders have more than one review row; order-level mean is used." A separate audit check for multi-review orders is not added (would require a new named block in `01_audit.sql`) — left for a future pass.

---

### SF14 — Multi-state customer comment says 39 (should be 37 for delivered)

**Status: FIXED**

`03_retention.sql` comment updated: "37 customers with orders in >1 state reassigned this way (delivered orders only; 39 across all statuses)."

---

### SF15 — `01_audit.sql` 8a gap comment

**Status: NOT FIXED**

The gap distribution comment in `01_audit.sql` block `8a` was not changed in this pass. The finding text in `eda.py` was softened in a prior round; no further change made here.

---

### SF16 — `eda.py` hardcodes 93,214 delivered customers

**Status: FIXED**

Hardcoded count removed. `eda.py` no longer prints a hardcoded customer count; the value is printed from the `ret_return_rates` SQL block (`total_delivered_customers = 93,358`).

---

## Pipeline verification

```
git clone /home/krish/intern/Olist-Retention-and-Revenue-Analytics /tmp/olist-round2-verify
cp /home/krish/intern/Olist-Retention-and-Revenue-Analytics/data/archive/*.csv \
   /tmp/olist-round2-verify/data/archive/
cd /tmp/olist-round2-verify
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python notebooks/load_data.py    # exit 0; all 9 tables exact row counts
python notebooks/eda.py          # exit 0; 12 charts saved
```

All 12 charts regenerated. All numbers printed by `eda.py` come from SQL query results, not hardcoded strings.

---

## Round 3 — targeted corrections (same branch)

1. **State significance test now compares each state against all other states combined** — p1 = k/n, p2 = (K-k)/(N-n), pooled = K/N, SE = sqrt(pooled*(1-pooled)*(1/n + 1/(N-n))) — instead of a national total that includes the state itself. Bonferroni correction kept. README wording updated to match; result unchanged: no state differs significantly.
2. **README same-day limitation corrected.** The 2.16% distinct-day rate does not exclude all 829 same-day-second-order customers: 786 had all orders on one day and are not repeaters; the other 43 later bought on another day and are counted among the 2,015 repeaters.
3. **Removed "SQL owns every metric/all metric definitions" claims** from the eda.py docstring and load_data.py docstring.
4. **run_recommendations() now takes every figure from query output**: delivered-order denominator from audit block 7a; outlier threshold computed from the delivery query's mean/stddev columns; Pearson r from anom_review_stats; AL/PA/CE rates from a new anom_state_outlier_rates SQL block; flagged seller and covered order counts from a new anom_seller_baseline SQL block. Only the proposed targets (1.5%, 1.0%) remain constants, labelled "Hypothesis (proposal)". Note: the median-based seller baseline query returns 159 sellers / 632 orders — this replaces the audit's 158/624, which was not reproducible exactly; README recommendation row updated accordingly.
5. **Deleted outputs/05_repeat_vs_onettime_buyers.png** — legacy chart not referenced or generated anywhere.
6. Added `large_file_skip_byte_limit = 0` to `.sqlfluff` so `05_anomalies.sql` (22 KB) is linted rather than skipped.
