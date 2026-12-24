-- 总体交易与欺诈金额指标（PostgreSQL）
WITH totals AS (
    SELECT
        COUNT(*) AS transactions,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount,
        SUM("TransactionAmt"::NUMERIC)::DOUBLE PRECISION AS transaction_amount
    FROM transactions
)
SELECT
    transactions,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount,
    transaction_amount,
    fraud_amount::DOUBLE PRECISION / NULLIF(transaction_amount, 0) AS amount_fraud_rate
FROM totals;
