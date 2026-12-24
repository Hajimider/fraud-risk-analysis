-- 邮箱组与设备类型交叉分析（PostgreSQL）
WITH grouped AS (
    SELECT
        COALESCE(p_email_group, '缺失') AS p_email_group,
        COALESCE("DeviceType", '缺失') AS "DeviceType",
        COUNT(*) AS transactions,
        SUM("isFraud")::BIGINT AS frauds,
        SUM(fraud_amount::NUMERIC)::DOUBLE PRECISION AS fraud_amount
    FROM transactions
    GROUP BY COALESCE(p_email_group, '缺失'), COALESCE("DeviceType", '缺失')
)
SELECT
    p_email_group,
    "DeviceType",
    transactions,
    frauds,
    frauds::DOUBLE PRECISION / NULLIF(transactions, 0) AS fraud_rate,
    fraud_amount
FROM grouped
ORDER BY
    fraud_amount DESC NULLS LAST,
    p_email_group COLLATE "C" ASC NULLS LAST,
    "DeviceType" COLLATE "C" ASC NULLS LAST;
