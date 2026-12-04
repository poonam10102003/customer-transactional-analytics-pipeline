import sqlite3
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split


def extract_and_clean(excel_path: str) -> pd.DataFrame:
    print(f"1. Extracting real-world dataset ({excel_path})...")
    df = pd.read_excel(excel_path, dtype={"InvoiceNo": str, "StockCode": str})
    initial_rows = len(df)

    # Rename columns to match our standardized analytical schema
    df = df.rename(columns={
        "InvoiceNo": "order_id",
        "CustomerID": "customer_id",
        "InvoiceDate": "order_date",
        "Quantity": "quantity",
        "UnitPrice": "unit_price",
        "Country": "category",  # Uses customer market/region for MoM growth tracking
    })

    # 1. Remove exact duplicate line items
    df = df.drop_duplicates().copy()

    # 2. Drop guest checkouts (missing CustomerID) required for customer-level RFM & retention
    df = df.dropna(subset=["customer_id"]).copy()
    df["customer_id"] = "CUST_" + df["customer_id"].astype(int).astype(str)

    # 3. Filter out cancelled invoices ('C' prefix), returns (Quantity <= 0), and invalid/zero prices
    df = df[~df["order_id"].str.startswith("C", na=False)]
    df = df[(df["quantity"] > 0) & (df["unit_price"] > 0)].copy()

    # 4. Standardize timestamps and derive signup_date from each customer's first purchase
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["signup_date"] = df.groupby("customer_id")["order_date"].transform("min")

    # 5. Compute line-item total and format dates as ISO strings for SQLite
    df["total_amount"] = (df["quantity"] * df["unit_price"]).round(2)
    df["order_date"] = df["order_date"].dt.strftime("%Y-%m-%d")
    df["signup_date"] = df["signup_date"].dt.strftime("%Y-%m-%d")
    df["category"] = df["category"].astype(str).str.strip()

    keep_cols = [
        "order_id", "customer_id", "signup_date",
        "order_date", "category", "quantity", "unit_price", "total_amount"
    ]
    df = df[keep_cols].reset_index(drop=True)

    print(f"   Cleaned line items: {len(df):,} (removed {initial_rows - len(df):,} guest/cancelled/invalid rows)")
    return df


def load_to_sqlite(df: pd.DataFrame, db_path: str) -> sqlite3.Connection:
    print("2. Loading clean data into SQLite (analytics.db)...")
    conn = sqlite3.connect(db_path)
    df.to_sql("transactions", conn, if_exists="replace", index=False)
    return conn


def run_sql_analytics(conn: sqlite3.Connection, sql_path: str) -> dict:
    print("3. Executing SQL analytical queries...")
    with open(sql_path, "r", encoding="utf-8") as f:
        raw_sql = f.read()

    statements = [s.strip() for s in raw_sql.split(";") if s.strip()]
    results = {
        "Cohort_Retention": pd.read_sql_query(statements[0], conn),
        "Customer_Segments": pd.read_sql_query(statements[1], conn),
        "Category_MoM_Growth": pd.read_sql_query(statements[2], conn),
    }
    return results


def train_churn_model(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    print("4. Engineering RFM features & training Random Forest churn model...")
    df_dt = df.copy()
    df_dt["order_date"] = pd.to_datetime(df_dt["order_date"])
    df_dt["signup_date"] = pd.to_datetime(df_dt["signup_date"])
    snapshot_date = df_dt["order_date"].max() + pd.Timedelta(days=1)

    rfm = (
        df_dt.groupby("customer_id")
        .agg(
            recency_days=("order_date", lambda x: (snapshot_date - x.max()).days),
            frequency=("order_id", "nunique"),
            monetary=("total_amount", "sum"),
            avg_basket_size=("quantity", "mean"),
            tenure_days=("signup_date", lambda x: (snapshot_date - x.min()).days),
        )
        .reset_index()
    )

    rfm["is_churned"] = (rfm["recency_days"] >= 60).astype(int)

    feature_cols = ["frequency", "monetary", "avg_basket_size", "tenure_days"]
    X = rfm[feature_cols]
    y = rfm["is_churned"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    model = RandomForestClassifier(n_estimators=150, max_depth=6, random_state=42)
    model.fit(X_train, y_train)

    y_prob = model.predict_proba(X_test)[:, 1]
    auc = roc_auc_score(y_test, y_prob)
    print(f"   Churn Model ROC-AUC Score: {auc:.3f}")

    rfm["churn_probability"] = model.predict_proba(X)[:, 1].round(3)
    rfm["risk_tier"] = pd.cut(
        rfm["churn_probability"],
        bins=[-0.01, 0.35, 0.65, 1.01],
        labels=["Low Risk", "Medium Risk", "High Risk"],
    )

    drivers_df = pd.DataFrame({
        "Feature": feature_cols,
        "Importance_Score": model.feature_importances_.round(4),
    }).sort_values("Importance_Score", ascending=False)

    return rfm.sort_values("churn_probability", ascending=False), drivers_df


def export_excel_report(tables: dict, output_path: str) -> None:
    print(f"5. Exporting multi-tab Excel report ({output_path})...")
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for sheet_name, dataframe in tables.items():
            dataframe.to_excel(writer, sheet_name=sheet_name[:31], index=False)
            worksheet = writer.sheets[sheet_name[:31]]
            for col in worksheet.columns:
                max_len = max(len(str(cell.value or "")) for cell in col) + 3
                worksheet.column_dimensions[col[0].column_letter].width = min(max_len, 32)
    print("Pipeline completed successfully!")


if __name__ == "__main__":
    clean_df = extract_and_clean("Online Retail.xlsx")
    db_conn = load_to_sqlite(clean_df, "analytics.db")
    sql_outputs = run_sql_analytics(db_conn, "queries.sql")
    churn_predictions, churn_drivers = train_churn_model(clean_df)

    report_tabs = {
        "Customer_Segments": sql_outputs["Customer_Segments"],
        "Cohort_Retention": sql_outputs["Cohort_Retention"],
        "Category_MoM_Growth": sql_outputs["Category_MoM_Growth"],
        "Churn_Risk_Scores": churn_predictions,
        "Churn_Feature_Drivers": churn_drivers,
    }
    export_excel_report(report_tabs, "executive_analytics_report.xlsx")
    db_conn.close()