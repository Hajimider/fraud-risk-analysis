-- =============================================================================
-- 02_daily_trend.hql
-- 迁移自: sql/02_daily_trend.sql
-- 功能: 按相对交易日汇总欺诈率，并计算 7 日滚动均值、30 日滚动窗口与前 30 日滑动基线
-- 防泄漏: prev_30d_baseline_rate 使用 ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
--         排除当日自身，对齐 fraud_da/monitoring.py 的 shift(1) 口径
-- 调优: 先按 rel_day 聚合后再开窗，避免明细级窗口导致的单节点 OOM 与数据倾斜
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.skewindata = false;  -- rel_day 约 182 天且量级均衡，无需两阶段打散

WITH daily AS (
    SELECT
        rel_day,
        COUNT(1)                                       AS transactions,
        SUM(COALESCE(CAST(is_fraud AS BIGINT), 0))     AS frauds,
        SUM(COALESCE(fraud_amount, 0.0))               AS fraud_amount
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
      AND rel_day IS NOT NULL
    GROUP BY rel_day
)
SELECT
    rel_day,
    transactions,
    frauds,
    CASE
        WHEN transactions = 0 THEN 0.0
        ELSE CAST(frauds AS DOUBLE) / transactions
    END                                                AS fraud_rate,
    fraud_amount,
    -- 7 日滚动平均欺诈率（对齐 PostgreSQL 02_daily_trend.sql）
    AVG(
        CASE
            WHEN transactions = 0 THEN 0.0
            ELSE CAST(frauds AS DOUBLE) / transactions
        END
    ) OVER (
        ORDER BY rel_day
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    )                                                  AS rolling_7d_rate,
    -- 30 日滚动平均欺诈率（含当日，用于中长期趋势观测）
    AVG(
        CASE
            WHEN transactions = 0 THEN 0.0
            ELSE CAST(frauds AS DOUBLE) / transactions
        END
    ) OVER (
        ORDER BY rel_day
        ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
    )                                                  AS rolling_30d_rate,
    -- 前 30 日交易加权滑动基线欺诈率（严格排除当日，防止自泄漏）
    CASE
        WHEN SUM(transactions) OVER (
            ORDER BY rel_day
            ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
        ) = 0 THEN NULL
        ELSE CAST(
            SUM(frauds) OVER (
                ORDER BY rel_day
                ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
            ) AS DOUBLE
        ) / SUM(transactions) OVER (
            ORDER BY rel_day
            ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
        )
    END                                                AS prev_30d_baseline_rate,
    COALESCE(
        SUM(transactions) OVER (
            ORDER BY rel_day
            ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
        ),
        0
    )                                                  AS rolling_30d_tx_cnt
FROM daily
ORDER BY rel_day;
