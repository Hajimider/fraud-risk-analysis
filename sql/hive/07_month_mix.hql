-- =============================================================================
-- 07_month_mix.hql
-- 迁移自: sql/07_month_mix.sql
-- 功能: 30 天时间块 x 产品线风险结构汇总 + 对称 Kitagawa 拆解基础表
-- 口径: 182 天按 30 天切分为 Block 0-5（6 个完整 30 天块）和 Block 6（2 天尾块）。
--       Kitagawa 拆解仅在完整块（days >= 30）上通过 LAG() 计算相邻块结构效应与费率效应，
--       尾块单独标记 is_complete = false，避免小样本尾块放大噪声。
-- 调优: 分组维度基数极小（7 块 x 5 产品 = 35 行），聚合后开窗开销可忽略
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.skewindata = true;

WITH grouped AS (
    SELECT
        block_30d,
        COALESCE(product_cd, '缺失')                   AS product_cd,
        COUNT(1)                                       AS n,
        SUM(COALESCE(CAST(is_fraud AS BIGINT), 0))     AS frauds,
        SUM(COALESCE(fraud_amount, 0.0))               AS fraud_amount
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
      AND block_30d IS NOT NULL
    GROUP BY block_30d, COALESCE(product_cd, '缺失')
),
block_days AS (
    SELECT
        block_30d,
        COUNT(DISTINCT rel_day)                        AS days
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
      AND block_30d IS NOT NULL
    GROUP BY block_30d
),
block_enriched AS (
    SELECT
        g.block_30d,
        g.product_cd,
        g.n,
        g.frauds,
        CASE WHEN g.n = 0 THEN 0.0 ELSE CAST(g.frauds AS DOUBLE) / g.n END
                                                       AS fraud_rate,
        g.fraud_amount,
        RANK() OVER (PARTITION BY g.block_30d ORDER BY g.n DESC)
                                                       AS mix_rank,
        SUM(g.n)      OVER (PARTITION BY g.block_30d)  AS block_transactions,
        SUM(g.frauds) OVER (PARTITION BY g.block_30d)  AS block_frauds,
        bd.days,
        CASE WHEN bd.days >= 30 THEN 1 ELSE 0 END      AS is_complete,
        CASE
            WHEN SUM(g.n) OVER (PARTITION BY g.block_30d) = 0 THEN 0.0
            ELSE CAST(g.n AS DOUBLE) / SUM(g.n) OVER (PARTITION BY g.block_30d)
        END                                            AS weight_w
    FROM grouped g
    JOIN block_days bd
      ON g.block_30d = bd.block_30d
),
kitagawa_lag AS (
    SELECT
        block_30d,
        product_cd,
        n,
        frauds,
        fraud_rate,
        fraud_amount,
        mix_rank,
        block_transactions,
        CASE
            WHEN block_transactions = 0 THEN 0.0
            ELSE CAST(block_frauds AS DOUBLE) / block_transactions
        END                                            AS block_fraud_rate,
        days,
        is_complete,
        weight_w,
        -- 仅在完整 30 天块之间取上一完整块份额 w0 与费率 r0
        LAG(block_30d)  OVER (PARTITION BY product_cd ORDER BY block_30d)
                                                       AS prev_block_30d,
        LAG(weight_w)   OVER (PARTITION BY product_cd ORDER BY block_30d)
                                                       AS prev_weight_w,
        LAG(fraud_rate) OVER (PARTITION BY product_cd ORDER BY block_30d)
                                                       AS prev_fraud_rate
    FROM block_enriched
    WHERE is_complete = 1
)
SELECT
    block_30d,
    product_cd,
    n,
    frauds,
    fraud_rate,
    fraud_amount,
    mix_rank,
    block_transactions,
    days,
    block_fraud_rate,
    is_complete,
    prev_block_30d                                     AS previous_complete_block,
    -- 对称 Kitagawa 拆解（单位: bp）：
    --   结构效应 = (w1 - w0) * (r0 + r1) / 2 * 10000
    --   费率效应 = (r1 - r0) * (w0 + w1) / 2 * 10000
    CASE
        WHEN prev_block_30d IS NULL THEN NULL
        ELSE (weight_w - COALESCE(prev_weight_w, 0.0))
             * ((COALESCE(prev_fraud_rate, 0.0) + fraud_rate) / 2.0) * 10000.0
    END                                                AS product_structure_effect_bp,
    CASE
        WHEN prev_block_30d IS NULL THEN NULL
        ELSE (fraud_rate - COALESCE(prev_fraud_rate, 0.0))
             * ((COALESCE(prev_weight_w, 0.0) + weight_w) / 2.0) * 10000.0
    END                                                AS product_rate_effect_bp
FROM kitagawa_lag

UNION ALL

-- 尾块（如 Block 6, 2 天）单独保留，不参与 Kitagawa 归因
SELECT
    block_30d,
    product_cd,
    n,
    frauds,
    fraud_rate,
    fraud_amount,
    mix_rank,
    block_transactions,
    CASE
        WHEN block_transactions = 0 THEN 0.0
        ELSE CAST(block_frauds AS DOUBLE) / block_transactions
    END                                                AS block_fraud_rate,
    days,
    is_complete,
    CAST(NULL AS INT)                                  AS previous_complete_block,
    CAST(NULL AS DOUBLE)                               AS product_structure_effect_bp,
    CAST(NULL AS DOUBLE)                               AS product_rate_effect_bp
FROM block_enriched
WHERE is_complete = 0

ORDER BY block_30d, mix_rank, product_cd;
