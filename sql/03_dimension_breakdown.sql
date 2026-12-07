-- 产品维度交易量、欺诈率与金额
WITH product_totals AS (
    SELECT
        ProductCD,
        COUNT(*) AS transactions,
        SUM(isFraud) AS frauds,
        SUM(fraud_amount) AS fraud_amount
    FROM transactions
    GROUP BY ProductCD
)
SELECT
    ProductCD,
    transactions,
    frauds,
    1.0 * frauds / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM product_totals
ORDER BY fraud_amount DESC;
