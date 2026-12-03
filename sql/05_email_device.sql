-- 业务问题：邮箱与设备分组风险如何？
-- 输入表：transactions；输出列：p_email_group, DeviceType, transactions, fraud_rate
SELECT p_email_group,DeviceType,COUNT(*) transactions,1.0*SUM(isFraud)/COUNT(*) fraud_rate FROM transactions GROUP BY p_email_group,DeviceType;
