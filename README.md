# Olist Retention & Revenue Analytics

> End-to-end Business Intelligence pipeline on the Brazilian E-Commerce (Olist) dataset.
> SQL owns every metric definition. Python runs queries and produces visuals.

Run `python notebooks/load_data.py` then `python notebooks/eda.py` to regenerate all numbers and charts from scratch.

---

## Key Findings

Five things a decision-maker needs in under a minute:

1. **Revenue grew 9x in 10 months then plateaued.** Monthly revenue went from R$127K in January 2017 to R$1.15M in November 2017 (9.0x). Through 2018 it held at ~R$1M/month. Volume drove this — overall average order value was R$160 and monthly AOV stayed flat throughout. Delivered revenue ends August 2018; September and October 2018 orders were canceled or still in transit at the dataset cutoff.

2. **2.1% of customers return for a second purchase on a different day.** Of 93,358 unique customers with at least one delivered order, 2,015 (2.1%) placed a second order on a later calendar day. Including same-day split orders raises this to 3.0% (2,801 of 93,214). Among distinct-day repeat buyers, 30% return within 30 days. Month-1 cohort retention averages 0.47% across mature cohorts (excluding two single-customer cohorts).

3. **Revenue is geographically concentrated.** São Paulo accounts for 37.4% of all revenue. The top 3 states (SP, RJ, MG) together are 62.5%. The top 3 product categories after correct payment allocation (health\_beauty, watches\_gifts, bed\_bath\_table) are 25.3% of revenue. Previous versions overstated category totals by 28% due to a join fan-out bug.

4. **Anomalies are real but require care in interpretation.** 13 daily revenue Z-score spikes (all positive — the global lower threshold is below zero, so drop anomalies require a different method). Rolling-median analysis flags 10 additional low-revenue days. 1,698 distinct orders exceed mean+3 stddev payment value (top outlier R$13,664 = 86x the mean). 1,614 orders have delivery times above mean+3 stddev; 38 of the worst cases share a 2017-09-19 delivery date, suggesting a possible batch/data-entry event rather than individual shipment failures.

5. **Late delivery is strongly associated with lower review scores.** Mean review score drops from 4.4 (delivery ≤7 days) to 2.3 (31–45 days). This is an observational association (Pearson r = −0.33), not a causal estimate, but it supports delivery SLA as the highest-leverage operational metric.

---

## Charts

### Revenue

**Monthly revenue and month-over-month growth (22 delivered-revenue months)**

![Monthly revenue](outputs/01_monthly_revenue_trend.png)

Revenue grew 9.0x from Jan 2017 (R$127K) to Nov 2017 (R$1.15M, +53.6% MoM). Growth flattened through 2018 at ~R$1M/month. The dataset has 22 months of delivered revenue (Oct 2016, Dec 2016, Jan–Aug 2017, Jan–Aug 2018); Sep/Oct 2018 orders did not reach delivered status before the cutoff.

---

**Top 15 product categories by allocated revenue**

![Revenue by category](outputs/02_revenue_by_category.png)

Revenue is allocated to categories proportionally by item price + freight, avoiding the fan-out from joining items directly to payments. health\_beauty leads at 9.2%, followed by watches\_gifts (8.2%) and bed\_bath\_table (7.9%). Top 3 = 25.3% of total.

---

**Revenue by customer state**

![Revenue by state](outputs/03_revenue_by_state.png)

SP (37.4%), RJ (13.3%), MG (11.8%). The 24 remaining states share 37.5%. Seller-gap analysis shows RJ and MG are under-supplied relative to their demand share despite being large markets.

---

**Average order value over time**

![Average order value](outputs/04_avg_order_value.png)

Overall AOV R$159.86 across 96,477 delivered orders. Monthly AOV was stable between R$146 and R$176 (excluding Dec 2016 which had one order). Revenue growth came entirely from order volume.

---

### Retention

**Repeat vs one-time buyers (distinct-day definition)**

![Repeat buyers](outputs/05_repeat_vs_onettime_buyers.png)

2.1% of customers placed a second order on a different calendar day. 829 customers had a second order on the same day as their first (same-day split orders); including these gives the commonly cited 3.0% figure. Both are reported; the distinct-day rate is the more conservative and meaningful measure.

---

**Time to second order — distinct-day repeat buyers**

![Time to second order](outputs/06_time_to_second_order.png)

Among 2,015 distinct-day repeat buyers: 30% return within 30 days, 15% within 31–60 days, and 20% between 91–180 days. The distribution is not monotonically decreasing — the 91–180 day bucket is larger than the 61–90 day bucket.

---

**Repeat rate by state with 95% Wilson confidence intervals**

![Retention by state](outputs/07_retention_by_state.png)

RO leads at 2.6% but its 95% CI is 1.2–5.6%, which overlaps the national rate of 2.2% (CI 2.1–2.3%). No state difference is statistically distinguishable from the national rate at the 95% level. State-level differences should be treated as directional, not significant.

---

**Cohort retention heatmap (calendar-month indexing)**

![Cohort heatmap](outputs/08_cohort_retention_heatmap.png)

Month age is calendar-month difference, not rolling 30 days. 2016-09 and 2016-12 (each size 1) are excluded from summary averages. Among 20 mature cohorts, average month-1 retention is 0.47%. The heatmap is scaled to 10% max so within-cohort variation is visible.

---

### Anomalies

**Daily revenue — Z-score spikes and rolling-median lows**

![Daily revenue anomalies](outputs/09_daily_revenue_anomalies.png)

Z-score method flags 13 spikes (all positive; the global lower threshold is −R$3,431 so drops cannot be flagged this way). Rolling 7-day median method flags 10 non-zero low days and 1 zero-revenue day. Nov 24 2017 (Black Friday) is the dominant spike at Z=10.5, R$175K vs R$25K daily mean.

---

**High-value order outliers — 1,698 distinct orders**

![Payment outliers](outputs/10_payment_outliers.png)

1,698 distinct orders exceed mean+3 stddev (R$816). Top outlier: R$13,664 in fixed\_telephony = 85.5x the mean order value. Previous versions reported 1,721 (order-category rows, not orders). Verify instalment plan completeness before treating as fraud.

---

**Delivery time outliers**

![Delivery outliers](outputs/11_delivery_outliers.png)

1,614 orders exceeded mean+3 stddev (41 days) delivery time. Worst case: 209 days. 38 of the worst cases share a 2017-09-19 delivered date — likely a batch/data-entry event. Customer-state rates are highest in AL (9.6%), PA (9.2%), CE (6.6%).

---

**Delivery time vs review score (observational association)**

![Delivery vs review](outputs/12_delivery_vs_review.png)

Mean review score drops from 4.4 for orders delivered in ≤7 days to 2.3 for 31–45 days, then partially recovers at 60+ days (2.2). Pearson r = −0.33. This is an association across 95,811 order-review pairs; one review per order (average where >1 exists).

---

## Recommendations

Each recommendation is an A/B-testable hypothesis, not a forecast.

| # | Finding | Action | Success Metric (hypothesis) |
|---|---------|--------|------------------------------|
| 1 | 2.1% distinct-day repeat rate; 30% of repeaters return within 30 days | A/B test a 2-email sequence: day-7 review + reorder nudge, day-21 category discount based on purchase history | Distinct-day second-order rate rises from 2.1% toward 4% in treated cohort within 90 days |
| 2 | SP/RJ/MG = 62.5% of revenue; BA, PE, RS are under-supplied (demand share > seller share; PR and SC are over-supplied) | Target seller acquisition in BA, PE, RS; track seller count and GMV monthly | Non-top-3 state revenue share grows from 37.5% toward 40% within 6 months |
| 3 | 1,614 delivery outliers; outlier orders have mean review score 1.8 vs 4.2 for normal deliveries | Flag 158 sellers with median delivery >2x platform median; notify customers at day 15 if unshipped; track review score | Delivery outlier rate drops from 1.7% toward 1.0% within 2 quarters; monitor flagged-seller review scores |

---

## Metric Definitions

| Metric | Definition | Source |
|--------|-----------|--------|
| **Monthly Revenue** | `SUM(payment_value)` for orders with `order_status = 'delivered'` and `payment_value > 0`, grouped by `STRFTIME('%Y-%m', order_purchase_timestamp)` | `sql/02_revenue.sql` — `rev_monthly` |
| **Revenue Growth Ratio** | `nov_2017_revenue / jan_2017_revenue` = 9.04x | `sql/02_revenue.sql` — `rev_growth_ratio` |
| **Allocated Category Revenue** | Each order's total payment is distributed across its items proportionally by `(price + freight_value) / order_item_total`. Avoids the items × payments fan-out that inflated totals by 28% in earlier versions. | `sql/02_revenue.sql` — `rev_by_category` |
| **Overall AOV** | `SUM(payment_value) / COUNT(DISTINCT order_id)` across all delivered orders with `payment_value > 0`. Payment rows summed per order first. = R$159.86 | `sql/02_revenue.sql` — `rev_overall_aov` |
| **Distinct-day Repeat Rate** | `COUNT(customer_unique_id WHERE distinct_purchase_days > 1) / COUNT(customer_unique_id) × 100`. Same-day orders (829 cases) count as one purchase event. = 2.1% | `sql/03_retention.sql` — `ret_repeat_rate` |
| **All-orders Repeat Rate** | Same as above but counting any second `order_id`, including same-day split orders. = 3.0% (2,801 of 93,214). Reported for reference in the eda.py output. | `sql/03_retention.sql` — `ret_repeat_rate` (comment) |
| **Time to Second Order** | `JULIANDAY(second_distinct_day) - JULIANDAY(first_distinct_day)` in integer days. Same-day orders excluded. | `sql/03_retention.sql` — `ret_time_to_second` |
| **Cohort Retention %** | For customers whose first delivered order falls in month M, the % who placed another delivered order in month M+N (calendar-month difference, not rolling 30 days). Computed as `active_customers / cohort_size × 100`. Tiny cohorts (size < 50) excluded from averages. | `sql/04_cohort.sql` — `cohort_activity` + `cohort_sizes` |
| **Daily Revenue Z-score** | `(daily_revenue - global_mean) / global_stddev` where `global_stddev = SQRT(AVG(x²) - AVG(x)²)` on non-zero revenue days. Lower threshold is negative (mean - 2sd = -R$3,431) so the Z-score method cannot flag revenue drops. | `sql/05_anomalies.sql` — `anom_daily_revenue` |
| **Rolling Median Ratio** | `daily_revenue / 7-day centred rolling median`. Flags days with ratio < 0.5 (low) or > 2.0 (high). Computed in Python on the SQL daily revenue output. Includes zero-revenue days. | `notebooks/eda.py` — `run_anomalies()` |
| **Payment Outlier** | Distinct order whose `SUM(payment_value)` exceeds `mean + 3 × stddev`. Returns 1,698 distinct orders (not 1,721 order-category rows). | `sql/05_anomalies.sql` — `anom_payment_outliers` |
| **Delivery Outlier** | Order whose `JULIANDAY(delivered) - JULIANDAY(purchased)` exceeds `mean + 3 × stddev` across delivered orders with non-null delivery dates. | `sql/05_anomalies.sql` — `anom_delivery_outliers` |
| **Seller Gap** | `demand_share_pct - seller_share_pct` by state. Negative = under-supplied (more demand than sellers). | `sql/06_seller_gap.sql` — `seller_gap` |

---

## Limitations

| Finding | Limitation | Impact |
|---------|-----------|--------|
| 2.1% distinct-day repeat rate | Dataset ends Oct 2018. Customers acquired mid-2018 have had less time to return. The 2.1% is a lower bound. | Cohort analysis shows the effect: 2018 cohorts have fewer follow-up months available. |
| Revenue plateaued in 2018 | Delivered data ends Aug 2018. We cannot distinguish between market saturation and dataset truncation. | Do not interpret the 2018 plateau as evidence of saturation without external market data. |
| Geographic concentration | Customer state is known; seller state also exists (sellers table). Revenue concentration may partly reflect SP-based sellers shipping nationally. | The seller-gap recommendation is based on demand vs seller share, not on seller shipment origin. |
| Same-day split orders | 829 customers have a second order on the same calendar day, seconds or minutes after the first. These look like split carts or duplicate submissions, not genuine repeat purchases. | The 3.0% all-orders figure includes these; the 2.1% distinct-day figure excludes them. Both are reported. |
| Cohort month indexing | Month age is calendar-month difference (e.g., Feb → Mar = month 1 regardless of day). A customer who orders on Feb 28 and returns on Mar 1 appears in month 1 (1 day later). 36% of month-1 returns occur >30 days after first order. | Cohort retention % is not equivalent to "returned within 30 days." The chart label says "calendar months." |
| Delivery outlier 2017-09-19 | 38 of the worst delivery cases share a single delivery date, suggesting a possible batch/data-entry event. | The 1,614 outlier count may overstate the number of genuinely late shipments. |
| Review score association | Pearson r = −0.33 between delivery days and review score. This is an association; we cannot rule out confounders (product category, seller quality, customer expectations). | The finding supports delivery SLA as a metric to track but does not establish causation. |
| No browsing, cost, or fraud data | No clickstream data exists (so "previously browsed category" is not actionable), no cost/margin data (so ROI cannot be estimated), no fraud labels (so fraud cannot be confirmed from order size alone). | Recommendation 1 uses purchase history only. Recommendation targets are hypotheses, not forecasts. |
| Product category nulls | 610 products (1.85%) have no category name; 13 products have category names missing from the translation table. Both appear as `uncategorised`. | Category share percentages are estimates. The uncategorised bucket is not shown in the top-15 chart. |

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

Tested on Python 3.14.8. The pinned packages in `requirements.txt` resolve cleanly on this version.

### 3. Build the SQLite database

```bash
python notebooks/load_data.py
```

Reads all 9 CSVs and writes `olist.db` to the project root. Prints row counts for each table.

### 4. Run the full analysis

```bash
python notebooks/eda.py
```

Runs all SQL queries, prints section-by-section findings, and saves 12 charts to `outputs/`. Runtime: under 2 minutes on a standard laptop.

The SQLite database (`olist.db`) and raw CSVs are excluded from version control via `.gitignore`.

---

## Project Structure

```
├── data/
│   └── archive/              # raw CSVs from Kaggle (not committed)
├── sql/
│   ├── 01_audit.sql          # row counts, nulls, duplicate PKs, broken FKs,
│   │                         # value sanity, payment reconciliation
│   ├── 02_revenue.sql        # monthly trend, growth ratio, category revenue
│   │                         # (fan-out-safe allocation), state revenue, AOV
│   ├── 03_retention.sql      # distinct-day repeat rate, time-to-second-order,
│   │                         # retention by state
│   ├── 04_cohort.sql         # cohort retention table with tiny-cohort flag
│   ├── 05_anomalies.sql      # daily revenue Z-score, payment outliers
│   │                         # (1 row/order), delivery outliers,
│   │                         # delivery vs review score
│   └── 06_seller_gap.sql     # demand vs seller share by state
├── notebooks/
│   ├── load_data.py          # loads CSVs -> olist.db, validates row counts
│   └── eda.py                # runs all SQL, produces and saves 12 charts
├── outputs/                  # saved chart images (committed)
│   ├── 01_monthly_revenue_trend.png
│   ├── 02_revenue_by_category.png
│   ├── 03_revenue_by_state.png
│   ├── 04_avg_order_value.png
│   ├── 05_repeat_vs_onettime_buyers.png
│   ├── 06_time_to_second_order.png
│   ├── 07_retention_by_state.png
│   ├── 08_cohort_retention_heatmap.png
│   ├── 09_daily_revenue_anomalies.png
│   ├── 10_payment_outliers.png
│   ├── 11_delivery_outliers.png
│   └── 12_delivery_vs_review.png
├── .sqlfluff                 # sqlfluff config: dialect=ansi, line-length=88
├── ruff.toml                 # ruff config: line-length=88
├── requirements.txt          # pinned versions
└── README.md
```

---

## Data Source

Olist Brazilian E-Commerce Public Dataset
[https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
Released under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
