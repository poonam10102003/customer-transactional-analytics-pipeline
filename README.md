# End-to-End Customer Transactional Analytics Pipeline

An automated ETL, SQL analytics, and machine learning pipeline built in **Python** and **SQLite** that transforms **541,909 real-world UK retail transactions** (UCI Online Retail Dataset) into executive business intelligence reports.

## Architecture & Workflow

1. **Real-World Data Ingestion (`Online Retail.xlsx`)**: Processes multi-item e-commerce invoices across international markets, containing real production anomalies such as guest checkouts (`CustomerID` nulls), cancelled invoices (`C`-prefixed IDs), negative return quantities, and zero-price entries.
2. **ETL & Data Quality Engine (`pipeline.py`)**: Deduplicates line items, filters out guest checkouts, cancelled invoices (`C` prefix), and invalid quantities/prices, derives customer `signup_date` from first purchase history, and loads clean records into `analytics.db`.
3. **Advanced SQL Analytics (`queries.sql`)**:
   - **Monthly Cohort Retention**: Tracks customer repeat purchase rates across Months 0–6 using CTEs.
   - **RFM Spend Segmentation**: Ranks customers via `DENSE_RANK()` and `NTILE(4)` into `VIP Champion`, `Loyal Repeat`, `Developing Buyer`, and `One-Time Buyer` tiers.
   - **Market MoM Revenue Growth**: Computes month-over-month revenue shifts across regions using `LAG()` window functions.
4. **Churn Prediction & Reporting (`pipeline.py`)**: Trains a Random Forest Classifier to score customer churn risk (60+ days inactivity) and exports all analytical tables into a formatted multi-sheet workbook (`executive_analytics_report.xlsx`).

## How to Run Locally

```bash
pip install pandas numpy scikit-learn openpyxl
python pipeline.py