-- 业务问题：产品维度风险差异如何？
-- 输入表：transactions；输出列：ProductCD, transactions, frauds, fraud_rate, fraud_amount
SELECT ProductCD,COUNT(*) transactions,SUM(isFraud) frauds,1.0*SUM(isFraud)/COUNT(*) fraud_rate,SUM(fraud_amount) fraud_amount FROM transactions GROUP BY ProductCD;
