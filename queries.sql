-- QUERY 1: Monthly Cohort Retention Analysis
WITH customer_cohorts AS (
    SELECT
        customer_id,
        strftime('%Y-%m', MIN(order_date)) AS cohort_month
    FROM transactions
    GROUP BY customer_id
),
cohort_activity AS (
    SELECT
        c.cohort_month,
        (CAST(strftime('%Y', t.order_date) AS INTEGER) - CAST(substr(c.cohort_month, 1, 4) AS INTEGER)) * 12 +
        (CAST(strftime('%m', t.order_date) AS INTEGER) - CAST(substr(c.cohort_month, 6, 2) AS INTEGER)) AS month_index,
        COUNT(DISTINCT t.customer_id) AS active_customers
    FROM transactions t
    JOIN customer_cohorts c ON t.customer_id = c.customer_id
    GROUP BY c.cohort_month, month_index
),
cohort_sizes AS (
    SELECT
        cohort_month,
        active_customers AS cohort_size
    FROM cohort_activity
    WHERE month_index = 0
)
SELECT
    a.cohort_month,
    s.cohort_size,
    a.month_index,
    a.active_customers,
    ROUND(100.0 * a.active_customers / s.cohort_size, 2) AS retention_pct
FROM cohort_activity a
JOIN cohort_sizes s ON a.cohort_month = s.cohort_month
WHERE a.month_index BETWEEN 0 AND 6
ORDER BY a.cohort_month, a.month_index;

-- QUERY 2: Customer Spend Ranking & RFM Segmentation
WITH customer_summary AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS total_orders,
        ROUND(SUM(total_amount), 2) AS total_spend,
        ROUND(AVG(total_amount), 2) AS avg_order_value,
        MIN(order_date) AS first_order_date,
        MAX(order_date) AS last_order_date
    FROM transactions
    GROUP BY customer_id
),
ranked_customers AS (
    SELECT
        *,
        DENSE_RANK() OVER (ORDER BY total_spend DESC) AS spend_rank,
        NTILE(4) OVER (ORDER BY total_spend DESC) AS spend_quartile
    FROM customer_summary
)
SELECT
    customer_id,
    spend_rank,
    total_orders,
    total_spend,
    avg_order_value,
    last_order_date,
    CASE
        WHEN spend_quartile = 1 AND total_orders >= 4 THEN 'VIP Champion'
        WHEN total_orders >= 3 THEN 'Loyal Repeat'
        WHEN total_orders = 2 THEN 'Developing Buyer'
        ELSE 'One-Time Buyer'
    END AS customer_segment
FROM ranked_customers
ORDER BY spend_rank;

-- QUERY 3: Category Month-over-Month (MoM) Revenue Growth
WITH monthly_category_sales AS (
    SELECT
        category,
        strftime('%Y-%m', order_date) AS sales_month,
        COUNT(DISTINCT order_id) AS total_orders,
        ROUND(SUM(total_amount), 2) AS monthly_revenue
    FROM transactions
    GROUP BY category, sales_month
)
SELECT
    category,
    sales_month,
    total_orders,
    monthly_revenue,
    LAG(monthly_revenue) OVER (PARTITION BY category ORDER BY sales_month) AS prev_month_revenue,
    ROUND(
        100.0 * (monthly_revenue - LAG(monthly_revenue) OVER (PARTITION BY category ORDER BY sales_month)) /
        NULLIF(LAG(monthly_revenue) OVER (PARTITION BY category ORDER BY sales_month), 0),
        2
    ) AS mom_growth_pct
FROM monthly_category_sales
ORDER BY category, sales_month;