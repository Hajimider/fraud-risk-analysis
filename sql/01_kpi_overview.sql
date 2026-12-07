-- 总体交易与欺诈金额指标
WITH totals AS (
    SELECT
        COUNT(*) AS transactions,
        SUM(isFraud) AS frauds,
        SUM(fraud_amount) AS fraud_amount,
        SUM(TransactionAmt) AS transaction_amount
    FROM transactions
)
SELECT
    transactions,
    frauds,
    1.0 * frauds / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount,
    transaction_amount,
    1.0 * fraud_amount / NULLIF(transaction_amount, 0) AS amount_fraud_rate
FROM totals;
