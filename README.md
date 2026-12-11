# E-Commerce Customer Retention Analysis (Olist)

**Tools:** SQL (SQLite), Python (pandas, matplotlib)
**Data:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/olistbr/brazilian-ecommerce) (real, anonymized orders, 2016 to 2018; licence CC BY-NC-SA 4.0). The data is not stored in this repo; download it from Kaggle.

## Business question
Which customers and product categories drive revenue, how many customers come back, and does delivery performance affect customer satisfaction?

## Data
| Table | What it holds |
|---|---|
| orders | order status and timestamps (purchase, delivery, estimated delivery) |
| customers | customer ID and unique customer ID, city, state |
| order_items | products, prices and freight per order |
| order_payments | payment value per order |
| order_reviews | review scores per order |
| products + category_translation | product categories (translated to English) |

Rows loaded: **99,441 orders (96,478 delivered) across 7 related tables**, 547,664 rows in total.

## Cleaning steps
- Converted all date columns to proper datetimes; invalid values became nulls.
- Checked every table for duplicate rows (none found) and logged null counts per table (153,259 null cells in total, mostly optional review text and delivery timestamps of undelivered orders). See `outputs/cleaning_log.csv`.
- Kept only `delivered` orders for revenue and retention metrics.
- Reviews can appear more than once per order, so scores were averaged per order before joining.
- Used `customer_unique_id` (not `customer_id`) to identify the same customer across orders.

## Method
- **SQL** (`queries.sql`): multi-table joins, aggregations, and two window functions (`LAG` for month-over-month revenue, `DENSE_RANK` for category ranking), plus repeat purchase rate and delivery-vs-review comparison.
- **Python** (`analysis.py`): pandas cleaning, loading the data into SQLite, running the queries, and saving charts.

## At a glance
| Metric | Value |
|---|---|
| Rows processed | 547,664 across 7 tables |
| Period covered | 2016-09-04 to 2018-10-17 |
| Data quality | 0 duplicate rows; 153,259 null cells reviewed |
| Delivered orders / revenue | 96,478 (97.0%) / R$15.42M (average order value R$159.85) |
| Late delivery rate | 8.0% of delivered orders (7,661 orders) |

## Key findings
1. **Repeat purchase is low:** only 3.0% of customers (2,801 of 93,358) ordered again, and 2.04% reordered within 90 days of their first order.
2. **Revenue is spread across categories:** health_beauty is the largest at 9.3% of revenue, followed by watches_gifts (8.8%) and bed_bath_table (7.7%). The top 3 together make about 25%.
3. **Late deliveries hurt reviews:** orders delivered late average 2.57 stars versus 4.29 for on-time orders, and 54.0% of late orders get 1 to 2 stars versus 9.2% of on-time orders.

## Recommendations
1. **Improve delivery reliability** in the regions and categories with the most late orders, since late delivery is linked to low reviews. Track on-time rate as a KPI. *Estimated impact: cutting late deliveries by half would avoid about 1,716 low (1 to 2 star) reviews, assuming late orders would then review like on-time orders.*
2. **Launch a post-purchase campaign** within the first 30 to 60 days to lift the repeat rate.
3. **Prioritise the top categories** for promotions and stock, and review the long tail for pruning.

## Charts
![Monthly revenue](monthly_revenue.png)
*Monthly revenue, Jan 2017 to Jan 2018 (delivered orders).*

![Review vs delivery](review_vs_delivery.png)

## How to run
```bash
pip install -r requirements.txt
# put the Olist CSV files in a folder named data/
python analysis.py
```
The script prints every query result, saves tables to `outputs/` and charts to `images/`, and finishes with a block of numbers for this README.

## Limitations
- Olist data covers a single marketplace in Brazil between 2016 and 2018, so results are illustrative, not current.
- Revenue is in the currency of the source data (Brazilian real, R$). Most customers order only once, so retention percentages for later months are small and noisy.
- Delivery lateness is measured against the estimated date shown in the data.
