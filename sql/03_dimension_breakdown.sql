-- 产品维度交易量、欺诈率与金额（PostgreSQL）
WITH product_totals AS (
    SELECT
        "ProductCD",
        COUNT(*) AS transactions,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount
    FROM transactions
    GROUP BY "ProductCD"
)
SELECT
    "ProductCD",
    transactions,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM product_totals
ORDER BY fraud_amount DESC NULLS LAST, "ProductCD" COLLATE "C" ASC NULLS LAST;
