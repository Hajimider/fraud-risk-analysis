-- =============================================================================
-- 05_email_device.hql
-- 迁移自: sql/05_email_device.sql
-- 功能: 付款方邮箱组 x 设备类型交叉风险聚合
-- 倾斜提示: device_type 在 W 产品线 (74.45%) 全量缺失，gmail.com+缺失 组合高度集中；
--           必须开启 map-side 聚合与两阶段聚合开关，避免单个 Reducer 处理超半数数据
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.skewindata = true;

WITH grouped AS (
    SELECT
        COALESCE(p_email_group, '缺失')                AS p_email_group,
        COALESCE(device_type, '缺失')                  AS device_type,
        COUNT(1)                                       AS transactions,
        SUM(COALESCE(CAST(is_fraud AS BIGINT), 0))     AS frauds,
        SUM(COALESCE(fraud_amount, 0.0))               AS fraud_amount
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
    GROUP BY
        COALESCE(p_email_group, '缺失'),
        COALESCE(device_type, '缺失')
)
SELECT
    p_email_group,
    device_type,
    transactions,
    frauds,
    CASE
        WHEN transactions = 0 THEN 0.0
        ELSE CAST(frauds AS DOUBLE) / transactions
    END                                                AS fraud_rate,
    fraud_amount
FROM grouped
ORDER BY fraud_amount DESC, p_email_group ASC, device_type ASC;
