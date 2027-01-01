<p align="center">
  <img src="img/banner.png" alt="Olist Retention & Revenue Analytics — Business Intelligence & SQL Analytics Pipeline" width="100%">
</p>

# Olist Retention & Revenue Analytics

[![DBERT Fellow](https://img.shields.io/badge/DBERT-Technical%20Fellow-blue?style=for-the-badge)](https://dbert.in/verify)
[![Credential ID](https://img.shields.io/badge/Credential-DBERT--FELLOW--2026-success?style=for-the-badge)](https://dbert.in/verify)
[![Turnitin Verified](https://img.shields.io/badge/Similarity-Under%2010%25-orange?style=for-the-badge)](https://dbert.in/verify)

> End-to-end Business Intelligence pipeline on the Brazilian E-Commerce (Olist) dataset.

**Internship Project** — completed as part of the **DBERT Technical Incubation Fellowship** (`DBERT-FELLOW-2026`) under the mentorship of **Mr. Abhinav Sharma**, Founder & Executive Director, DBERT / DBERT Technical Council. Issued on behalf of the DBERT Council. Verify at [dbert.in/verify](https://dbert.in/verify).

Run `python notebooks/load_data.py` then `python notebooks/eda.py` to regenerate all numbers and charts.

---

## Key Findings

Five things a decision-maker needs in under a minute:

1. **Revenue grew 9x in ten months then held steady.** Monthly revenue went from R$127K in January 2017 to R$1.15M in November 2017 (9.0x). Through 2018 it held at roughly R$1M/month. Order volume accounted for almost all of this growth arithmetically — AOV fell from R$170 in January 2017 to R$158 in November 2017, so the 9x revenue increase was accompanied by a modest decline in spend per order, not an increase. Delivered revenue ends August 2018; September and October 2018 orders were canceled or still in transit at the dataset cutoff.

2. **Very few customers come back.** The 30-day return rate is **0.66%** (577 of 86,909 customers observed for at least 30 days). The 90-day return rate is **1.30%** (978 of 75,387 customers). These are lower bounds because customers acquired late in 2018 have had less time to return. 2,015 customers bought again on a later calendar day. 786 had all their orders on the same day and are not counted as repeaters.

3. **Revenue is geographically and categorically concentrated.** São Paulo accounts for 37.4% of all revenue; the top 3 states (SP, RJ, MG) are 62.5%. After correcting a join fan-out in earlier versions, the top 3 product categories are health\_beauty (9.2%), watches\_gifts (8.2%), and bed\_bath\_table (7.9%) — together 25.3% of revenue.

4. **Anomalies are identifiable and mostly explainable.** The daily revenue analysis starts from 2017-01-05 (9 sparse pre-2017 days excluded to avoid inflating std dev). From that date, 12 Z-score spikes were found — all positive; the lower threshold is below zero so revenue drops require a rolling-median method instead. The Nov 24 2017 Black Friday spike (Z=10.5, R$175K) dominates. 1,614 delivery outliers exist; 38 share a 2017-09-19 delivery date, suggesting a possible batch/data-entry event.

5. **Late delivery is associated with lower review scores.** Mean review score drops from 4.4 (deliveries ≤7 days) to 2.3 (31–45 days). On-time orders average 4.3 vs 2.6 for late orders (Pearson r=−0.33, 95,824 order-review pairs). This is an observational association, not a causal estimate.

---

## Charts

### Revenue

**Monthly revenue and month-over-month growth (22 delivered-revenue months)**

![Monthly revenue](outputs/01_monthly_revenue_trend.png)

Revenue grew 9.0x from Jan 2017 (R$127K) to Nov 2017 (R$1.15M, +53.6% MoM). Growth flattened through 2018. The dataset has 22 months of delivered revenue (Oct 2016, Dec 2016, Jan–Dec 2017, and Jan–Aug 2018).

---

**Top 15 product categories by allocated revenue**

![Revenue by category](outputs/02_revenue_by_category.png)

Revenue is allocated to categories proportionally by item price + freight. health\_beauty leads at 9.2%, followed by watches\_gifts (8.2%) and bed\_bath\_table (7.9%). Top 3 = 25.3% of total. An earlier version overstated category totals by 28% due to a join fan-out bug.

---

**Revenue by customer state**

![Revenue by state](outputs/03_revenue_by_state.png)

SP (37.4%), RJ (13.3%), MG (11.8%). The 24 remaining states share 37.5%.

---

**Average order value over time**

![Average order value](outputs/04_avg_order_value.png)

Overall AOV R$159.86 across 96,477 delivered orders. Excluding Dec 2016 (one order at R$19.62), monthly AOV ranged from R$146 (Jul 2017) to R$176 (Oct 2016). Order volume accounted for the growth arithmetically; spend per order did not increase.

---

### Retention

**30-day and 90-day follow-up restricted return rates**

![Return rates](outputs/05_return_rates.png)

The 30-day rate is 0.66% and the 90-day rate is 1.30%. Both are lower bounds because customers acquired late in 2018 have incomplete follow-up. The 2,015 all-time distinct-day repeaters (2.16% of 93,358 customers) are shown for reference.

---

**Time to second order — distinct-day repeat buyers**

![Time to second order](outputs/06_time_to_second_order.png)

Among 2,015 distinct-day repeat buyers: 30% return within 30 days. The distribution is not monotonically decreasing — the 91–180 day bucket (21%) is larger than the 61–90 day bucket (10%).

---

**90-day return rate by state with 95% Wilson confidence intervals**

![Retention by state](outputs/07_retention_by_state.png)

ES leads at 1.95% but its 95% CI is 1.4–2.8%, which overlaps the national 90-day rate of 1.30% (CI 1.2–1.4%). Comparing each state against all other states combined (not a national total that includes the state itself) with a Bonferroni correction for 24 comparisons (alpha = 0.002), no state difference remains significant.

---

**Cohort retention heatmap (calendar-month indexing)**

![Cohort heatmap](outputs/08_cohort_retention_heatmap.png)

23 cohorts total; 2 tiny (size=1, excluded from averages); 21 mature; 19 have a month-1 observation. Average month-1 retention across those 19 = **0.48%**. Month age is calendar-month difference, not rolling 30 days. 2016-10 has no month-1 observation. 2018-08 is dropped (month 0 only). Scale is 0–10% so within-cohort variation is visible.

---

### Anomalies

**Daily revenue Z-score spikes and rolling-median lows (from 2017-01-05)**

![Daily revenue anomalies](outputs/09_daily_revenue_anomalies.png)

Analysis starts 2017-01-05 — 9 sparse pre-2017 days excluded to avoid inflating the standard deviation. From that date: 602 days, no zero-revenue days. 12 Z-score spikes (all positive; lower threshold is below zero). Rolling-median method flags 8 additional low-revenue days.

---

**High-value order outliers — 1,698 distinct orders**

![Payment outliers](outputs/10_payment_outliers.png)

1,698 distinct orders exceed mean+3 stddev (R$816). Top outlier: R$13,664 = 85.5x the mean order value. An earlier version reported 1,721 (order-category rows, not orders).

---

**Delivery time outliers**

![Delivery outliers](outputs/11_delivery_outliers.png)

1,614 orders exceeded mean+3 stddev (41 days). Worst case: 209 days. 38 of these outliers share a 2017-09-19 delivery date (21 of the worst 50); 282 delivered orders in total were recorded on that date, suggesting a possible batch/data-entry event. Customer-state outlier rates are highest in AL (9.6%), PA (9.2%), CE (6.6%).

---

**Delivery time vs review score (observational association)**

![Delivery vs review](outputs/12_delivery_vs_review.png)

Mean review score drops from 4.4 (≤7 days) to 2.3 (31–45 days), then partially recovers at 60+ days. Pearson r=−0.33 across 95,824 order-review pairs (one review per order, average where >1 exists). This is an association, not a causal estimate.

---

## Recommendations

Two recommendations, each tied to a finding and an A/B-testable hypothesis.

| # | Finding | Action | Success metric (hypothesis) |
|---|---------|--------|------------------------------|
| 1 | 30-day return rate 0.66% (577 of 86,909); 90-day rate 1.30%. Lower bounds due to late-2018 censoring. | A/B test a 2-email sequence: day-7 review request + reorder nudge, day-21 category discount based on purchase history (no browsing data available) | 30-day return rate rises from 0.66% toward 1.5% in the treated cohort within 90 days. Confirm with an A/B test before scaling. Track 90-day rate as the secondary metric. |
| 2 | 1,614 delivery outliers (1.7%); on-time mean review 4.3 vs late 2.6 (Pearson r=−0.33, association not causation); AL, PA, CE have the highest customer-state outlier rates | Flag sellers with median delivery >2x platform median (158 sellers covering 624 orders); notify customers at day 15 if unshipped; track mean review score for flagged sellers | Delivery outlier rate drops from 1.7% toward 1.0% within 2 quarters. Validate with a pilot before platform-wide demotion policy. |

---

## Metric Definitions

| Metric | Definition | Source |
|--------|-----------|--------|
| **Monthly Revenue** | `SUM(payment_value)` for delivered orders with `payment_value > 0`, grouped by calendar month | `sql/04_revenue_trends.sql` — `rev_monthly` |
| **Revenue Growth Ratio** | `nov_2017_revenue / jan_2017_revenue` = 9.04x | `sql/04_revenue_trends.sql` — `rev_growth_ratio` |
| **Allocated Category Revenue** | Each order's total payment is distributed across its items proportionally by `(price + freight_value) / order_item_total`. Avoids the items × payments fan-out that inflated totals by 28% in earlier versions. | `sql/05_revenue_breakdowns.sql` — `rev_by_category` |
| **Overall AOV** | `SUM(payment_value) / COUNT(DISTINCT order_id)` = R$159.86 across 96,477 delivered orders | `sql/04_revenue_trends.sql` — `rev_overall_aov` |
| **30-day Return Rate** | Customers whose first delivered order is on or before 2018-07-30 (at least 30 days of follow-up) who placed a second delivered order on a later calendar day within 30 days. = 0.66% (577 / 86,909) | `sql/06_retention_rates.sql` — `ret_return_rates` |
| **90-day Return Rate** | Same logic, 90-day window, denominator cutoff 2018-05-31. = 1.30% (978 / 75,387) | `sql/06_retention_rates.sql` — `ret_return_rates` |
| **Distinct-day Repeat Rate** | Customers with delivered orders on more than one calendar day / total delivered customers. = 2.16% (2,015 / 93,358). | `sql/06_retention_rates.sql` — `ret_return_rates` |
| **Cohort Retention %** | `active_customers / cohort_size × 100` per cohort per calendar-month age. Computed in SQL. Tiny cohorts (size < 50) excluded from averages. Month age is calendar-month difference, not rolling 30 days. | `sql/08_cohort_retention.sql` — `cohort_retention` |
| **Daily Revenue Z-score** | `(daily_revenue − mean) / stddev` on delivered revenue days from 2017-01-05 onward (602 days, no gaps). Lower threshold is negative so drops cannot be Z-score flagged. | `sql/09_anomalies_daily_revenue.sql` — `anom_daily_revenue` |
| **Rolling Median Ratio** | `daily_revenue / 7-day centred rolling median`. Computed in Python on the SQL daily revenue output. Flags days with ratio < 0.5. | `notebooks/eda.ipynb` — Anomalies |
| **Payment Outlier** | Distinct order whose `SUM(payment_value)` exceeds mean + 3 × stddev. 1,698 distinct orders. | `sql/10_anomalies_payment_outliers.sql` — `anom_payment_outliers` |
| **Delivery Outlier** | Order whose delivery days exceed mean + 3 × stddev. 1,614 orders. | `sql/11_anomalies_delivery.sql` — `anom_delivery_outliers` |
| **Pearson r (delivery vs review)** | Computed in SQL from order-level delivery days and mean review score (one review per order). = −0.334, n=95,824 pairs. | `sql/11_anomalies_delivery.sql` — `anom_review_stats` |
| **Seller Gap** | `seller_share_pct - demand_share_pct` by state; negative means the state is under-supplied (demand exceeds seller share). | `sql/13_seller_gap.sql` — `seller_gap` |

---

## Limitations

| Finding | Limitation | Impact |
|---------|-----------|--------|
| 0.66% / 1.30% return rates | Customers acquired after Jul/May 2018 are excluded from 30d/90d denominators. These are lower bounds, not equilibrium figures. | Cohort data shows later cohorts have fewer follow-up months. The true long-run rate is higher. |
| Revenue growth 2018 | Delivered data ends Aug 2018. We cannot distinguish market dynamics from dataset truncation. | Do not interpret the 2018 plateau without external data. |
| Geographic concentration | Customer state is known; seller state also exists. Revenue concentration may partly reflect SP-based sellers shipping nationally. | Use `sql/13_seller_gap.sql` for a demand-vs-supply view by state. |
| Same-day split orders | 829 customers have a second order on the same calendar day as their first. The 2.16% distinct-day rate does not exclude all of them: 786 had all their orders on one day and are not repeaters; the other 43 later bought on another day and are counted among the 2,015 repeaters. | The all-orders figure (2,801 / 93,358 = 3.0%) additionally counts the 786 same-day-only customers and is reported once for reference. |
| Cohort month indexing | Month age is calendar-month difference. A customer who orders on Feb 28 and returns on Mar 1 appears in month 1. 2016-10 has no month-1 observation. | Cohort retention % is not equivalent to "returned within 30 days." Charts label this explicitly. |
| Delivery batch event | 38 outliers share 2017-09-19 as delivery date (21 of the worst 50); 282 delivered orders total on that date. | The 1,614 outlier count may overstate genuine late shipments. |
| Review score association | Pearson r=−0.33 between delivery days and review score. Confounders (product category, seller quality) cannot be ruled out. | Do not treat this as a causal estimate. |
| No browsing, cost, or fraud data | No clickstream data exists; personalisation in Rec 1 is limited to past purchases. No cost/margin data for ROI estimation. No fraud labels. | Recommendation targets are hypotheses requiring A/B tests, not forecasts. |
| Product category nulls | 610 products (1.85%) have no category name; 13 products have category names missing from the translation table. Both appear as `uncategorised`. | Category share percentages are estimates. |
| Review grain | 99,224 review rows; 814 duplicate `review_id`; 547 orders have more than one review row. Order-level mean is used in delivery-review analysis. | Audit check `5e` flags duplicate `review_id`. Multi-review orders are documented in the SQL comment. |

---

## Setup

### 1. Get the data

Download the Olist Brazilian E-Commerce dataset from Kaggle:
[https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

Place all 9 CSV files inside `data/archive/`:

```
data/archive/
  olist_customers_dataset.csv
  olist_geolocation_dataset.csv
  olist_order_items_dataset.csv
  olist_order_payments_dataset.csv
  olist_order_reviews_dataset.csv
  olist_orders_dataset.csv
  olist_products_dataset.csv
  olist_sellers_dataset.csv
  product_category_name_translation.csv
```

### 2. Create a virtual environment and install dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Tested on Python 3.14.8. Add `python_requires = ">=3.9"` or pin with `.python-version` if reproducibility across versions is required.

### 3. Build the SQLite database

```bash
python notebooks/load_data.py
```

Reads all 9 CSVs and writes `olist.db`. Verifies exact row counts against the Kaggle dataset — exits with an error if any table mismatches.

### 4. Run the full analysis

```bash
jupyter nbconvert --to notebook --execute --inplace notebooks/eda.ipynb
```

Or open interactively with `jupyter lab notebooks/eda.ipynb` and run all cells.

Runs all SQL queries from `sql/`, prints findings, displays inline charts, and saves 12 PNGs to `outputs/`. Runtime: under 2 minutes.

The SQLite database (`olist.db`) and raw CSVs are excluded from version control via `.gitignore`.

### 5. Run the interactive dashboard locally

```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

Opens at `http://localhost:8501`. Requires `olist.db` to already exist (step 3).

---

## Deploying the Dashboard to Streamlit Community Cloud

A live public URL takes about 5 minutes:

1. **Push this repo to GitHub** (public or private — both work).
2. Go to [share.streamlit.io](https://share.streamlit.io/) and click **New app**.
3. Set:
   - **Repository:** your GitHub repo URL
   - **Branch:** `main`
   - **Main file path:** `dashboard/app.py`
4. Click **Deploy**. Streamlit will install from `dashboard/requirements.txt` automatically.
5. The app will fail on first load because `olist.db` is not in the repo (it's in `.gitignore`).  
   To fix this, add a [Streamlit secret](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management) or use one of these two options:

   **Option A — commit a pre-built database** (simplest for submission):
   ```bash
   # Remove olist.db from .gitignore, then:
   git add olist.db
   git commit -m "add olist.db for dashboard deployment"
   git push
   ```

   **Option B — build the DB in the cloud** (add a `packages.txt` and a startup script):  
   Not recommended for Streamlit Cloud — the CSV files are too large to include in the repo.  
   Use Option A for the submission live demo.

6. Copy the generated `https://<your-app>.streamlit.app` URL — this is your **Live Demo URL** for submission.

---

## Project Structure

```
├── data/
│   └── archive/              # raw CSVs from Kaggle (not committed)
├── sql/
│   ├── 01_audit_counts_and_nulls.sql         # row counts and null rates
│   ├── 02_audit_keys_and_joins.sql           # duplicate PKs, multi-review orders, FKs
│   ├── 03_audit_sanity_and_reconciliation.sql # status, value checks, payment gap, customer IDs
│   ├── 04_revenue_trends.sql                 # monthly trend, growth ratio, AOV
│   ├── 05_revenue_breakdowns.sql             # category allocation and state revenue
│   ├── 06_retention_rates.sql                # 30d/90d return rates and rate by state
│   ├── 07_retention_time_to_second.sql       # days to second order and buckets
│   ├── 08_cohort_retention.sql               # cohort sizes, activity, retention %
│   ├── 09_anomalies_daily_revenue.sql        # daily Z-score spikes (from 2017-01-05)
│   ├── 10_anomalies_payment_outliers.sql     # high-value order outliers
│   ├── 11_anomalies_delivery.sql             # delivery outliers, review stats, seller baseline
│   ├── 12_anomalies_summary.sql              # anomaly counts by type
│   └── 13_seller_gap.sql                     # demand vs seller share by state
├── notebooks/
│   ├── load_data.py                          # loads CSVs -> olist.db; verifies exact row counts
│   └── eda.ipynb                             # runs all SQL, shows and saves 12 charts
├── outputs/                  # saved chart images (committed)
├── .sqlfluff                 # dialect=ansi, line-length=88
├── ruff.toml                 # line-length=88
├── requirements.txt          # pinned versions
├── FIXES.md                  # audit fix log
└── README.md
```

---

## Data Source

Olist Brazilian E-Commerce Public Dataset
[https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
Released under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).

---

## Accreditation & Credential Verification

- **Author:** Kavyansh Kumar Baghel
- **Domain Track:** Data Analyst
- **Program:** DBERT Technical Incubation Fellowship
- **Credential ID:** `DBERT-C2-I7379-487D23`
- **Verification Portal:** [https://dbert.in/verify](https://dbert.in/verify?certid=DBERT-C2-I7379-487D23)
