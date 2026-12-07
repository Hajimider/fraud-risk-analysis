-- 邮箱组与设备类型交叉分析
WITH grouped AS (
    SELECT
        COALESCE(p_email_group, '缺失') AS p_email_group,
        COALESCE(DeviceType, '缺失') AS DeviceType,
        COUNT(*) AS transactions,
        SUM(isFraud) AS frauds,
        SUM(fraud_amount) AS fraud_amount
    FROM transactions
    GROUP BY COALESCE(p_email_group, '缺失'), COALESCE(DeviceType, '缺失')
)
SELECT
    p_email_group,
    DeviceType,
    transactions,
    frauds,
    1.0 * frauds / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM grouped
ORDER BY fraud_amount DESC;
