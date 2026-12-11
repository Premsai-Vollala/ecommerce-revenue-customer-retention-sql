-- Olist E-Commerce Retention Analysis: SQL queries (SQLite dialect)
-- Tables: customers, orders, order_items, order_payments, order_reviews, products, category_translation
-- Each query starts with a "-- name:" line so analysis.py can run them one by one.

-- name: q1_overview
SELECT
    COUNT(*)                                                    AS total_orders,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
    ROUND(100.0 * SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) / COUNT(*), 1) AS delivered_pct,
    MIN(order_purchase_timestamp)                               AS first_order,
    MAX(order_purchase_timestamp)                               AS last_order
FROM orders;

-- name: q2_monthly_revenue_mom
-- Monthly revenue and month-over-month growth (CTEs + LAG window function)
WITH delivered AS (
    SELECT order_id,
           strftime('%Y-%m', order_purchase_timestamp) AS order_month
    FROM orders
    WHERE order_status = 'delivered'
),
order_value AS (
    SELECT order_id, SUM(payment_value) AS revenue
    FROM order_payments
    GROUP BY order_id
),
monthly AS (
    SELECT d.order_month,
           COUNT(*)       AS orders,
           SUM(v.revenue) AS revenue
    FROM delivered d
    JOIN order_value v ON v.order_id = d.order_id
    GROUP BY d.order_month
)
SELECT order_month,
       orders,
       ROUND(revenue, 2) AS revenue,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY order_month))
             / LAG(revenue) OVER (ORDER BY order_month), 1) AS mom_growth_pct
FROM monthly
ORDER BY order_month;

-- name: q3_top_categories
-- Category revenue, share of total and rank (DENSE_RANK window function)
WITH cat_rev AS (
    SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category,
           SUM(oi.price)                  AS revenue,
           COUNT(DISTINCT oi.order_id)    AS orders
    FROM order_items oi
    JOIN orders o   ON o.order_id = oi.order_id AND o.order_status = 'delivered'
    JOIN products p ON p.product_id = oi.product_id
    LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name
    GROUP BY 1
)
SELECT category,
       orders,
       ROUND(revenue, 2) AS revenue,
       ROUND(100.0 * revenue / SUM(revenue) OVER (), 1) AS revenue_share_pct,
       DENSE_RANK() OVER (ORDER BY revenue DESC)        AS revenue_rank
FROM cat_rev
ORDER BY revenue_rank
LIMIT 15;

-- name: q4_customer_value_tiers
-- Customer value tiers by total spend (NTILE window function)
WITH cust AS (
    SELECT c.customer_unique_id,
           COUNT(DISTINCT o.order_id) AS orders,
           SUM(p.payment_value)       AS total_spend
    FROM orders o
    JOIN customers c      ON c.customer_id = o.customer_id
    JOIN order_payments p ON p.order_id = o.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
tiered AS (
    SELECT *, NTILE(4) OVER (ORDER BY total_spend DESC) AS spend_quartile
    FROM cust
)
SELECT CASE spend_quartile WHEN 1 THEN 'High value'
                           WHEN 2 THEN 'Upper mid'
                           WHEN 3 THEN 'Lower mid'
                           ELSE 'Low' END                       AS tier,
       COUNT(*)                                                  AS customers,
       ROUND(SUM(total_spend), 2)                                AS revenue,
       ROUND(100.0 * SUM(total_spend) / SUM(SUM(total_spend)) OVER (), 1) AS revenue_share_pct,
       ROUND(AVG(orders), 2)                                     AS avg_orders
FROM tiered
GROUP BY spend_quartile
ORDER BY spend_quartile;

-- name: q5_repeat_purchase_rate
WITH cust_orders AS (
    SELECT c.customer_unique_id, COUNT(DISTINCT o.order_id) AS orders
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT COUNT(*) AS customers,
       SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM cust_orders;

-- name: q6_repeat_within_90_days
-- Share of customers who place a second order within 90 days of the first (ROW_NUMBER)
WITH seq AS (
    SELECT c.customer_unique_id,
           o.order_purchase_timestamp AS ts,
           ROW_NUMBER() OVER (PARTITION BY c.customer_unique_id
                              ORDER BY o.order_purchase_timestamp) AS order_seq
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    WHERE o.order_status = 'delivered'
),
first_second AS (
    SELECT f.customer_unique_id, f.ts AS first_ts, s.ts AS second_ts
    FROM seq f
    LEFT JOIN seq s ON s.customer_unique_id = f.customer_unique_id AND s.order_seq = 2
    WHERE f.order_seq = 1
)
SELECT COUNT(*) AS customers,
       SUM(CASE WHEN second_ts IS NOT NULL
                 AND julianday(second_ts) - julianday(first_ts) <= 90 THEN 1 ELSE 0 END) AS repeat_90d,
       ROUND(100.0 * SUM(CASE WHEN second_ts IS NOT NULL
                 AND julianday(second_ts) - julianday(first_ts) <= 90 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_90d_pct
FROM first_second;

-- name: q7_delivery_vs_review
-- Do late deliveries get lower review scores?
WITH rev AS (
    SELECT order_id, AVG(review_score) AS review_score
    FROM order_reviews
    GROUP BY order_id
),
d AS (
    SELECT o.order_id,
           CASE WHEN julianday(o.order_delivered_customer_date) > julianday(o.order_estimated_delivery_date)
                THEN 'Late' ELSE 'On time' END AS delivery_status,
           r.review_score
    FROM orders o
    JOIN rev r ON r.order_id = o.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
)
SELECT delivery_status,
       COUNT(*)                          AS orders,
       ROUND(AVG(review_score), 2)       AS avg_review_score,
       ROUND(100.0 * SUM(CASE WHEN review_score <= 2 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_low_reviews
FROM d
GROUP BY delivery_status;
