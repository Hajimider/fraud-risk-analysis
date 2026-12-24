-- 金额分箱，以明确的区间边界计算欺诈率（PostgreSQL）
WITH amount_groups AS (
    SELECT
        CASE
            WHEN "TransactionAmt" IS NULL THEN '缺失'
            WHEN "TransactionAmt" < 25 THEN '<25'
            WHEN "TransactionAmt" < 50 THEN '25-50'
            WHEN "TransactionAmt" < 100 THEN '50-100'
            WHEN "TransactionAmt" < 200 THEN '100-200'
            WHEN "TransactionAmt" < 500 THEN '200-500'
            WHEN "TransactionAmt" < 1000 THEN '500-1000'
            ELSE '>=1000'
        END AS amount_band,
        "isFraud",
        fraud_amount,
        "TransactionAmt"
    FROM transactions
),
band_totals AS (
    SELECT
        amount_band,
        COUNT(*) AS transactions,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount
    FROM amount_groups
    GROUP BY amount_band
)
SELECT
    amount_band,
    transactions,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM band_totals
ORDER BY CASE amount_band
    WHEN '<25' THEN 1
    WHEN '25-50' THEN 2
    WHEN '50-100' THEN 3
    WHEN '100-200' THEN 4
    WHEN '200-500' THEN 5
    WHEN '500-1000' THEN 6
    WHEN '>=1000' THEN 7
    ELSE 8
END;
