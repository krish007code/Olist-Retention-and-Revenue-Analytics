# Olist Retention & Revenue Analytics

> End-to-end Business Intelligence pipeline on the Brazilian E-Commerce (Olist) dataset.
> SQL owns every metric definition. Python runs queries and produces visuals.

A reader can verify every number by running `python notebooks/eda.py` from a fresh environment.

---

## Key Findings

Five things a decision-maker needs in under a minute:

1. **Revenue grew 22× in 10 months then plateaued.** Monthly revenue went from R$127K in January 2017 to R$1.15M in November 2017 (Black Friday). Through 2018 it held at ~R$1M/month. Volume drove this — average order value stayed flat at R$155 throughout.

2. **97% of customers never return.** Of 93,358 unique customers, only 3.0% placed a second order. Among those who did, 51% came back within 30 days. After 30 days the probability of return drops sharply. Month-1 cohort retention averages 5.4% across all cohorts.

3. **Revenue is geographically concentrated.** São Paulo accounts for 37.4% of all revenue. The top 3 states (SP, RJ, MG) together are 62.5%. The top 3 product categories (bed\_bath\_table, health\_beauty, computers\_accessories) are 24.6% of revenue.

4. **Anomalies are real and explainable.** 13 daily revenue spikes (all positive, no outage days), dominated by Black Friday 2017 (Z=10.5, R$175K in a single day vs. a R$25K daily mean). 1,614 orders had delivery times exceeding mean+3 stddev — worst case 209 days — pointing to specific carrier or region failures.

5. **What you'd do next has a measurable target.** See recommendations below.

---

## Charts

### Revenue

**Monthly revenue trend and month-over-month growth**

![Monthly revenue trend](outputs/01_monthly_revenue_trend.png)

Revenue grew steadily through 2017. The November 2017 Black Friday spike (R$1.15M, +53.6% MoM) stands out clearly. Growth flattened in 2018, suggesting the platform had reached saturation in existing markets.

---

**Top 15 product categories by total revenue**

![Revenue by category](outputs/02_revenue_by_category.png)

Household and personal categories dominate. The top 3 (bed\_bath\_table, health\_beauty, computers\_accessories) together account for nearly a quarter of all revenue.

---

**Revenue by customer state**

![Revenue by state](outputs/03_revenue_by_state.png)

São Paulo's 37.4% share reflects its size, but the gap to RJ (13.3%) and MG (11.8%) suggests structural concentration rather than pure population scaling.

---

**Average order value over time**

![Average order value](outputs/04_avg_order_value.png)

AOV is remarkably stable across 25 months. Revenue growth came entirely from order volume, not from customers spending more per order.

---

### Retention

**Repeat vs one-time buyers**

![Repeat buyers](outputs/05_repeat_vs_onettime_buyers.png)

The scale of one-time buyers (97%) makes re-engagement the single largest untapped growth lever on the platform.

---

**Time to second order — distribution among repeat buyers**

![Time to second order](outputs/06_time_to_second_order.png)

Half of all repeat buyers return within 30 days. This is the window where re-engagement interventions have the highest return.

---

**Repeat purchase rate by state**

![Retention by state](outputs/07_retention_by_state.png)

RO (3.9%) and MT (3.3%) outperform the 3.0% national average. Understanding what drives higher loyalty in smaller states could inform platform-wide policy.

---

**Cohort retention heatmap**

![Cohort heatmap](outputs/08_cohort_retention_heatmap.png)

Every cohort drops from 100% at month 0 to under 1% at month 1. The pattern is consistent across all 22 cohorts — this is structural, not seasonal. No cohort shows meaningful recovery after month 2.

---

### Anomalies

**Daily revenue timeline — flagged anomalies (|Z| > 2.0)**

![Daily revenue anomalies](outputs/09_daily_revenue_anomalies.png)

All 13 anomalies are upward spikes. Zero days fell below the threshold, meaning the platform never had a detectable outage or traffic collapse in this dataset.

---

**High-value order outliers (Z > 3)**

![Payment outliers](outputs/10_payment_outliers.png)

1,721 orders exceeded mean+3 stddev payment value. The top outlier was R$13,664 in fixed\_telephony (Z=61.7) — 40× the mean order value. These warrant fraud review and instalment plan verification.

---

**Delivery time outliers (Z > 3)**

![Delivery outliers](outputs/11_delivery_outliers.png)

1,614 orders exceeded mean+3 stddev delivery time. The distribution has a long right tail — the worst 50 cases are likely data errors or genuinely lost shipments, not statistical noise.

---

## Recommendations

Each recommendation is tied to a specific finding and a measurable success metric.

| # | Finding | Action | Success Metric |
|---|---------|--------|----------------|
| 1 | 97% of customers never return; 51% of the 3% who do return within 30 days | Launch a 3-email re-engagement sequence starting at day 7 post-delivery: review request + cross-sell, day-14 personalised reorder nudge, day-25 discount on previously browsed category | Second-order rate rises from 3.0% to ≥ 5.0% within 90 days of rollout, measured on the treated cohort |
| 2 | SP/RJ/MG are 62.5% of revenue; 24 other states are under-served despite existing demand | Run a targeted seller acquisition campaign in RS, PR, SC — states with 4–5% demand share but below-average seller density; offer reduced commission for 6 months | Revenue share from non-top-3 states grows from 37.5% to ≥ 42% within 6 months, with no decline in absolute revenue in SP/RJ/MG |
| 3 | 1,614 delivered orders exceeded mean+3 stddev delivery time; worst case 209 days | Flag sellers whose median delivery time exceeds 2× the platform median; require fulfilment partner enrolment or face listing demotion; notify customers proactively at day 15 if order has not shipped | Orders exceeding mean+3 stddev delivery time drop from 1.7% to ≤ 0.8% of delivered orders within 2 quarters |

---

## Metric Definitions

| Metric | Definition | Source |
|--------|-----------|--------|
| **Monthly Revenue** | `SUM(payment_value)` for orders with `order_status = 'delivered'` and `payment_value > 0`, grouped by `STRFTIME('%Y-%m', order_purchase_timestamp)` | `sql/02_revenue.sql` — `rev_monthly` |
| **MoM Growth %** | `(this_month_revenue − prev_month_revenue) / prev_month_revenue × 100`, computed via `LAG()` window function | `sql/02_revenue.sql` — `rev_monthly` |
| **Average Order Value (AOV)** | `SUM(payment_value) / COUNT(DISTINCT order_id)` per month; payment rows are summed per order first to handle instalments correctly | `sql/02_revenue.sql` — `rev_aov` |
| **Repeat Purchase Rate** | `COUNT(customer_unique_id WHERE order_count > 1) / COUNT(customer_unique_id) × 100` for all customers with at least one delivered order | `sql/03_retention.sql` — `ret_repeat_rate` |
| **Time to Second Order** | `JULIANDAY(second_order_timestamp) − JULIANDAY(first_order_timestamp)` in integer days, using `ROW_NUMBER()` to identify first and second orders per `customer_unique_id` | `sql/03_retention.sql` — `ret_time_to_second` |
| **Cohort Retention %** | For customers whose first delivered order falls in month M (`cohort_month`), the percentage who placed another delivered order in month M+N (`month_age`). Computed as `active_customers / cohort_size × 100` | `sql/04_cohort.sql` — `cohort_activity` + `cohort_sizes` |
| **Daily Revenue Z-score** | `(daily_revenue − global_mean) / global_stddev` where `global_stddev = SQRT(AVG(x²) − AVG(x)²)` (population std dev; SQLite has no native `STDDEV`) | `sql/05_anomalies.sql` — `anom_daily_revenue` |
| **Revenue Anomaly Flag** | `is_anomaly = 1` when `ABS(z_score) > 2.0` | `sql/05_anomalies.sql` — `anom_daily_revenue` |
| **Payment Outlier** | Order whose `SUM(payment_value)` exceeds `mean + 3 × stddev` across all delivered orders | `sql/05_anomalies.sql` — `anom_payment_outliers` |
| **Delivery Outlier** | Order whose `JULIANDAY(delivered) − JULIANDAY(purchased)` exceeds `mean + 3 × stddev` across all delivered orders with non-null delivery dates | `sql/05_anomalies.sql` — `anom_delivery_outliers` |

---

## Limitations

What the data cannot tell you — and what that means for each finding:

| Finding | Limitation | Impact |
|---------|-----------|--------|
| 97% one-time buyer rate | The dataset ends October 2018. Customers acquired in mid-2018 have had less time to return. True long-run retention may be slightly higher. | The 3.0% repeat rate is a lower bound, not an equilibrium figure. |
| Black Friday revenue spikes | We know when spikes occurred but not whether they were driven by discounts, ad spend, or organic demand. | The re-engagement recommendation is directionally correct but the channel and discount depth need A/B testing. |
| Geographic concentration | We have customer state but not seller state for revenue attribution. High SP revenue may partly reflect SP-based sellers shipping nationally. | The geographic expansion recommendation should be validated against seller-side data before committing budget. |
| Delivery outliers | 8 delivered orders have null delivery dates (excluded). Some of the 209-day cases may be data entry errors rather than genuine delays. | The 1.7% outlier rate is an upper bound. Manual review of the top-50 cases is needed before escalating to sellers. |
| Product category nulls | 610 products (1.85%) have no category name. These flow through as `uncategorised` in revenue queries and may distort category rankings slightly. | Category share percentages are estimates, not exact. |
| No customer demographics | Age, gender, and income are absent. Segmentation beyond geography is not possible with this dataset alone. | The re-engagement email sequence cannot be personalised beyond purchase history and category. |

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

### 3. Build the SQLite database

```bash
python notebooks/load_data.py
```

This reads all 9 CSVs and writes `olist.db` to the project root.
Expected output: all 9 tables with row counts matching Kaggle's published figures.

### 4. Run the full analysis

```bash
python notebooks/eda.py
```

This runs all SQL queries, prints section-by-section findings, and saves 11 charts to `outputs/`.
Total runtime: under 2 minutes on a standard laptop.

The SQLite database (`olist.db`) and raw CSVs are excluded from version control via `.gitignore`.

---

## Project Structure

```
├── data/
│   └── archive/              # raw CSVs from Kaggle (not committed)
├── sql/
│   ├── 01_audit.sql          # row counts, nulls, duplicate PKs, broken FKs,
│   │                         # value sanity, payment reconciliation
│   ├── 02_revenue.sql        # monthly trend + MoM growth, by category,
│   │                         # by state, average order value
│   ├── 03_retention.sql      # repeat rate, time-to-second-order,
│   │                         # retention by state
│   ├── 04_cohort.sql         # cohort retention table, cohort sizes
│   └── 05_anomalies.sql      # daily revenue Z-score, payment outliers,
│                             # delivery time outliers
├── notebooks/
│   ├── load_data.py          # loads CSVs → olist.db, validates row counts
│   └── eda.py                # runs all SQL, produces and saves 11 charts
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
│   └── 11_delivery_outliers.png
├── .sqlfluff                 # sqlfluff config: dialect=ansi, line-length=88
├── ruff.toml                 # ruff config: line-length=88, PD/B/UP rules
├── requirements.txt          # pinned versions
└── README.md
```

---

## Data Source

Olist Brazilian E-Commerce Public Dataset  
[https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)  
Released under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
