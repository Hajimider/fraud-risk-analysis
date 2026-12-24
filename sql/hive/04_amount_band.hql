-- =============================================================================
-- 04_amount_band.hql
-- 迁移自: sql/04_amount_band.sql
-- 功能: 金额分箱交易量、欺诈率与近似损失（显式左闭右开区间边界）
-- 调优: 分箱枚举仅 8 类，开启 map-side 聚合即可消除 Shuffle 热点
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.skewindata = true;

WITH amount_groups AS (
    SELECT
        CASE
            WHEN transaction_amt IS NULL THEN '缺失'
            WHEN transaction_amt < 25    THEN '<25'
            WHEN transaction_amt < 50    THEN '25-50'
            WHEN transaction_amt < 100   THEN '50-100'
            WHEN transaction_amt < 200   THEN '100-200'
            WHEN transaction_amt < 500   THEN '200-500'
            WHEN transaction_amt < 1000  THEN '500-1000'
            ELSE '>=1000'
        END                                            AS amount_band,
        COALESCE(CAST(is_fraud AS BIGINT), 0)          AS is_fraud,
        COALESCE(fraud_amount, 0.0)                    AS fraud_amount
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
),
band_totals AS (
    SELECT
        amount_band,
        COUNT(1)                                       AS transactions,
        SUM(is_fraud)                                  AS frauds,
        SUM(fraud_amount)                              AS fraud_amount
    FROM amount_groups
    GROUP BY amount_band
)
SELECT
    amount_band,
    transactions,
    frauds,
    CASE
        WHEN transactions = 0 THEN 0.0
        ELSE CAST(frauds AS DOUBLE) / transactions
    END                                                AS fraud_rate,
    fraud_amount
FROM band_totals
ORDER BY
    CASE amount_band
        WHEN '<25'      THEN 1
        WHEN '25-50'    THEN 2
        WHEN '50-100'   THEN 3
        WHEN '100-200'  THEN 4
        WHEN '200-500'  THEN 5
        WHEN '500-1000' THEN 6
        WHEN '>=1000'   THEN 7
        ELSE 8
    END;
