-- 业务问题：相对日趋势如何变化？
-- 输入表：transactions；输出列：rel_day, transactions, frauds, fraud_rate, fraud_amount
SELECT rel_day,COUNT(*) transactions,SUM(isFraud) frauds,1.0*SUM(isFraud)/COUNT(*) fraud_rate,SUM(fraud_amount) fraud_amount FROM transactions GROUP BY rel_day ORDER BY rel_day;
