-- 按相对日期汇总，并计算七日滚动欺诈率（PostgreSQL）
WITH daily AS (
    SELECT
        rel_day,
        COUNT(*) AS transactions,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount
    FROM transactions
    GROUP BY rel_day
)
SELECT
    rel_day,
    transactions,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount,
    AVG(frauds::DOUBLE PRECISION / NULLIF(transactions, 0)) OVER (
        ORDER BY rel_day ASC NULLS LAST
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS rolling_7d_rate
FROM daily
ORDER BY rel_day ASC NULLS LAST;
