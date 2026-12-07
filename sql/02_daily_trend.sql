-- 按相对日期汇总，并计算七日滚动欺诈率
WITH daily AS (
    SELECT
        rel_day,
        COUNT(*) AS transactions,
        SUM(isFraud) AS frauds,
        SUM(fraud_amount) AS fraud_amount
    FROM transactions
    GROUP BY rel_day
)
SELECT
    rel_day,
    transactions,
    frauds,
    1.0 * frauds / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount,
    AVG(1.0 * frauds / NULLIF(transactions, 0)) OVER (
        ORDER BY rel_day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS rolling_7d_rate
FROM daily
ORDER BY rel_day;
