-- 业务问题：整体交易与欺诈规模是多少？
-- 输入表：transactions；输出列：transactions, frauds, fraud_rate, transaction_amount, fraud_amount
SELECT COUNT(*) transactions,SUM(isFraud) frauds,1.0*SUM(isFraud)/COUNT(*) fraud_rate,SUM(TransactionAmt) transaction_amount,SUM(fraud_amount) fraud_amount FROM transactions;
