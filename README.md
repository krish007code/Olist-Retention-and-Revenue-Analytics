# Olist Retention & Revenue Analytics

> End-to-end Business Intelligence pipeline on the Brazilian E-Commerce dataset.  
> SQL owns all metric definitions. Python runs queries and produces visuals.

---

## Key Findings

_Populated after analysis is complete._

---

## Charts

_Populated after analysis is complete._

---

## Recommendations

| Finding | Action | Success Metric |
|---------|--------|----------------|
| _TBD_ | _TBD_ | _TBD_ |

---

## Metric Definitions

| Metric | Definition | Source Query |
|--------|-----------|--------------|
| Monthly Revenue | Sum of `payment_value` for orders with status `delivered`, grouped by calendar month | `sql/02_revenue.sql` |
| Repeat Purchase Rate | % of customers with more than one distinct `order_id` | `sql/03_retention.sql` |
| Time to Second Order | Days between a customer's first and second `order_purchase_timestamp` | `sql/03_retention.sql` |
| Cohort Retention % | For customers whose first order falls in month M, the % who placed another order in month M+N | `sql/04_cohort.sql` |
| Revenue Anomaly | A day where daily revenue is more than 2 standard deviations from the trailing mean | `sql/05_anomalies.sql` |

---

## Limitations

_Populated after analysis is complete._

---

## Setup

### 1. Get the data
Download the Olist Brazilian E-Commerce dataset from Kaggle:  
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

Place all CSVs inside `data/archive/`.

### 2. Create a virtual environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Build the database and run the analysis
```bash
python notebooks/eda.py
```

Charts are saved to `outputs/`. The SQLite database (`olist.db`) is generated automatically and is not committed to the repository.

---

## Project Structure

```
├── data/
│   └── archive/          # raw CSVs from Kaggle (not committed)
├── sql/
│   ├── 01_audit.sql      # row counts, nulls, broken joins
│   ├── 02_revenue.sql    # monthly trend, by category, by state
│   ├── 03_retention.sql  # repeat rate, time-to-second-order
│   ├── 04_cohort.sql     # cohort retention table
│   └── 05_anomalies.sql  # Z-score flags, delivery outliers
├── notebooks/
│   └── eda.py            # runs SQL, produces and saves charts
├── outputs/              # saved chart images
├── requirements.txt
└── README.md
```
