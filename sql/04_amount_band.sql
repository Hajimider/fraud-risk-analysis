-- 业务问题：各金额段风险如何？
-- 输入表：transactions；输出列：amount_band, transactions, frauds, fraud_rate
SELECT amount_band,COUNT(*) transactions,SUM(isFraud) frauds,1.0*SUM(isFraud)/COUNT(*) fraud_rate FROM transactions GROUP BY amount_band;
