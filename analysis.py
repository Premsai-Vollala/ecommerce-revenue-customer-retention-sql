"""
Olist E-Commerce Customer Retention Analysis
--------------------------------------------
Loads the public Olist CSVs, cleans them with pandas, runs the SQL in queries.sql
through SQLite, builds a cohort retention table in pandas, saves charts and prints
the numbers for your README and resume.

How to run (free): python analysis.py   (or paste each "# %%" block into a Google Colab cell)
Data: download "Brazilian E-Commerce Public Dataset by Olist" from Kaggle and put the CSV
files in a folder called data/ next to this script. Do not commit the data (licence: CC BY-NC-SA 4.0).
"""
# %% Imports and settings
import re
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

DATA_DIR = Path("data")
OUT_DIR = Path("outputs")
IMG_DIR = Path("images")
OUT_DIR.mkdir(exist_ok=True)
IMG_DIR.mkdir(exist_ok=True)

FILES = {
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}
DATE_COLS = {
    "orders": [
        "order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ],
    "order_reviews": ["review_creation_date", "review_answer_timestamp"],
}

# %% 1. Load the tables
tables = {name: pd.read_csv(DATA_DIR / fname) for name, fname in FILES.items()}
for name, df in tables.items():
    print(f"{name:22s} rows={len(df):>8,}  cols={df.shape[1]}")

# %% 2. Clean: dates, duplicates, nulls (log everything for the README)
cleaning_log = []
for name, df in tables.items():
    for col in DATE_COLS.get(name, []):
        df[col] = pd.to_datetime(df[col], errors="coerce")
    before = len(df)
    df.drop_duplicates(inplace=True)
    dropped = before - len(df)
    null_cells = int(df.isna().sum().sum())
    cleaning_log.append({"table": name, "rows": len(df), "duplicates_removed": dropped, "null_cells": null_cells})

cleaning_df = pd.DataFrame(cleaning_log)
cleaning_df.to_csv(OUT_DIR / "cleaning_log.csv", index=False)
print("\nCleaning log")
print(cleaning_df.to_string(index=False))

# Orders delivered without a delivery date, or reviews duplicated per order, are handled inside the SQL.

# %% 3. Load into SQLite so the SQL in queries.sql can run (dates stored as text)
con = sqlite3.connect("olist.db")
for name, df in tables.items():
    out = df.copy()
    for col in DATE_COLS.get(name, []):
        out[col] = out[col].dt.strftime("%Y-%m-%d %H:%M:%S")
    out.to_sql(name, con, if_exists="replace", index=False)

# %% 4. Run every query in queries.sql
sql_text = Path("queries.sql").read_text(encoding="utf-8")
parts = re.split(r"^-- name:\s*(\w+)\s*$", sql_text, flags=re.MULTILINE)
queries = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}

results = {}
for qname, sql in queries.items():
    results[qname] = pd.read_sql_query(sql, con)
    results[qname].to_csv(OUT_DIR / f"{qname}.csv", index=False)
    print(f"\n=== {qname} ===")
    print(results[qname].head(15).to_string(index=False))

# %% 5. Cohort retention in pandas (first-purchase month vs months since)
orders = tables["orders"]
customers = tables["customers"]
delivered = orders[orders["order_status"] == "delivered"].merge(
    customers[["customer_id", "customer_unique_id"]], on="customer_id", how="inner"
)
delivered["order_month"] = delivered["order_purchase_timestamp"].dt.to_period("M")
delivered["cohort_month"] = delivered.groupby("customer_unique_id")["order_month"].transform("min")
delivered["month_index"] = (delivered["order_month"] - delivered["cohort_month"]).apply(lambda x: x.n)

cohort_counts = (
    delivered.groupby(["cohort_month", "month_index"])["customer_unique_id"].nunique().unstack(fill_value=0)
)
cohort_size = cohort_counts[0]
retention = cohort_counts.divide(cohort_size, axis=0).round(4) * 100
retention = retention.loc[cohort_size[cohort_size >= 50].index]  # ignore tiny cohorts
retention.iloc[:, :7].to_csv(OUT_DIR / "cohort_retention_pct.csv")
print("\nCohort retention (% of cohort active in month N), first 7 months")
print(retention.iloc[:, :7].round(2).head(12).to_string())

# %% 6. Charts (screenshots for your README)
monthly = results["q2_monthly_revenue_mom"]
fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(monthly["order_month"], monthly["revenue"], marker="o")
ax.set_title("Monthly revenue (delivered orders)")
ax.set_ylabel("Revenue")
ax.tick_params(axis="x", rotation=60)
fig.tight_layout()
fig.savefig(IMG_DIR / "monthly_revenue.png", dpi=150)
plt.close(fig)

dv = results["q7_delivery_vs_review"]
fig, ax = plt.subplots(figsize=(5, 4))
ax.bar(dv["delivery_status"], dv["avg_review_score"], color=["#d9534f", "#5cb85c"][: len(dv)])
ax.set_title("Average review score: late vs on-time delivery")
ax.set_ylim(0, 5)
fig.tight_layout()
fig.savefig(IMG_DIR / "review_vs_delivery.png", dpi=150)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 6))
heat = retention.iloc[:, :7]
im = ax.imshow(heat.values, aspect="auto", cmap="Blues")
ax.set_xticks(range(heat.shape[1]))
ax.set_xticklabels([f"M{c}" for c in heat.columns])
ax.set_yticks(range(len(heat)))
ax.set_yticklabels([str(i) for i in heat.index])
ax.set_title("Cohort retention (%)")
fig.colorbar(im)
fig.tight_layout()
fig.savefig(IMG_DIR / "cohort_heatmap.png", dpi=150)
plt.close(fig)

# %% 7. Numbers for your README and resume (copy these exactly)
ov = results["q1_overview"].iloc[0]
rep = results["q5_repeat_purchase_rate"].iloc[0]
r90 = results["q6_repeat_within_90_days"].iloc[0]
cat = results["q3_top_categories"]
tiers = results["q4_customer_value_tiers"]
dv_map = dv.set_index("delivery_status")

print("\n" + "=" * 60)
print("NUMBERS FOR YOUR RESUME / README")
print("=" * 60)
print(f"Orders analysed:              {int(ov['total_orders']):,}")
print(f"Related tables used:          {len(tables)}")
print(f"Delivered orders:             {int(ov['delivered_orders']):,} ({ov['delivered_pct']}%)")
print(f"Unique customers (delivered): {int(rep['customers']):,}")
print(f"Repeat customers (any time):  {rep['repeat_rate_pct']}%")
print(f"Reordered within 90 days:     {r90['repeat_90d_pct']}%")
print(f"Top category:                 {cat.iloc[0]['category']} ({cat.iloc[0]['revenue_share_pct']}% of revenue)")
top_tier = tiers.iloc[0]
print(f"High-value tier:              {top_tier['revenue_share_pct']}% of revenue from {int(top_tier['customers']):,} customers")
if {"Late", "On time"} <= set(dv_map.index):
    print(f"Avg review, late vs on time:  {dv_map.loc['Late','avg_review_score']} vs {dv_map.loc['On time','avg_review_score']}")
    print(f"Low reviews (1-2 stars):      late {dv_map.loc['Late','pct_low_reviews']}% vs on-time {dv_map.loc['On time','pct_low_reviews']}%")
print("Duplicates removed / nulls per table: see outputs/cleaning_log.csv")

# --- Extra numbers recruiters like: scale, data quality, business size, sized impact ---
total_rows = int(cleaning_df["rows"].sum())
dupes = int(cleaning_df["duplicates_removed"].sum())
null_cells = int(cleaning_df["null_cells"].sum())
total_revenue = float(monthly["revenue"].sum())
delivered_orders = int(ov["delivered_orders"])
aov = total_revenue / delivered_orders if delivered_orders else float("nan")
span = f"{str(ov['first_order'])[:10]} to {str(ov['last_order'])[:10]}"
print("\n--- SCALE AND DATA QUALITY ---")
print(f"Total rows processed:         {total_rows:,} across {len(tables)} tables")
print(f"Period covered:               {span}")
print(f"Duplicate rows removed:       {dupes:,}")
print(f"Null cells found:             {null_cells:,}")
print("\n--- BUSINESS SIZE ---")
print(f"Total revenue (delivered):    {total_revenue:,.0f} (currency units in the data)")
print(f"Average order value:          {aov:,.2f}")
if {"Late", "On time"} <= set(dv_map.index):
    late_orders = int(dv_map.loc["Late", "orders"])
    all_orders = int(dv_map["orders"].sum())
    late_rate = 100 * late_orders / all_orders
    gap = (dv_map.loc["Late", "pct_low_reviews"] - dv_map.loc["On time", "pct_low_reviews"]) / 100
    avoided = 0.5 * late_orders * gap
    print(f"Late delivery rate:           {late_rate:.1f}% of delivered orders")
    print("\n--- SIZED IMPACT (estimate, say so in the README) ---")
    print(f"If late deliveries were cut by half, about {avoided:,.0f} fewer 1-2 star reviews")
    print("  (assumes late orders would then review like on-time orders)")
con.close()
