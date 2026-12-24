-- =============================================================================
-- 01_kpi_overview.hql
-- 迁移自: sql/01_kpi_overview.sql
-- 功能: 总体交易笔数、欺诈笔数、笔数欺诈率、欺诈金额敞口与金额欺诈率 (bp)
-- 参数: ${start_dt}, ${end_dt} —— 必须传入以触发 ORC 分区裁剪
-- 调优: 开启 map-side 聚合降低 Shuffle；单层全局聚合无 Key 倾斜风险
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.mapaggr.checkinterval = 100000;

WITH totals AS (
    SELECT
        COUNT(1)                                       AS transactions,
        SUM(COALESCE(CAST(is_fraud AS BIGINT), 0))     AS frauds,
        SUM(COALESCE(fraud_amount, 0.0))               AS fraud_amount,
        SUM(COALESCE(transaction_amt, 0.0))            AS transaction_amount
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
)
SELECT
    transactions,
    frauds,
    CASE
        WHEN transactions = 0 THEN 0.0
        ELSE CAST(frauds AS DOUBLE) / transactions
    END                                                AS fraud_rate,
    fraud_amount,
    transaction_amount,
    CASE
        WHEN transaction_amount = 0.0 THEN 0.0
        ELSE fraud_amount / transaction_amount
    END                                                AS amount_fraud_rate,
    ROUND(
        CASE
            WHEN transaction_amount = 0.0 THEN 0.0
            ELSE (fraud_amount / transaction_amount) * 10000.0
        END,
        2
    )                                                  AS amount_fraud_rate_bp
FROM totals;
