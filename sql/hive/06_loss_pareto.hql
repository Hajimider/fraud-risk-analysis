-- =============================================================================
-- 06_loss_pareto.hql
-- 迁移自: sql/06_loss_pareto.sql
-- 功能: 按 ProductCD x card6 x amount_band 汇总近似欺诈金额，计算帕累托累计损失与交易占比
-- 语法差异: PostgreSQL 的 NULLS LAST / COLLATE "C" 排序在低版本 Hive 中需显式改写，
--           此处改写为 CASE WHEN col IS NULL THEN 1 ELSE 0 END, col 实现 NULLS LAST
-- 调优: 聚合后组合数仅百级（远小于明细表），全局窗口开窗成本极低；
--       聚合阶段开启 map-side 预聚合应对 W + debit 组合热点倾斜
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.skewindata = true;

WITH grouped AS (
    SELECT
        product_cd,
        card6,
        amount_band,
        COUNT(1)                                       AS n,
        SUM(COALESCE(fraud_amount, 0.0))               AS loss
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
    GROUP BY product_cd, card6, amount_band
),
ranked AS (
    SELECT
        product_cd,
        card6,
        amount_band,
        n,
        loss,
        SUM(loss) OVER (
            ORDER BY
                loss DESC,
                CASE WHEN product_cd  IS NULL THEN 1 ELSE 0 END ASC, COALESCE(product_cd,  '') ASC,
                CASE WHEN card6       IS NULL THEN 1 ELSE 0 END ASC, COALESCE(card6,       '') ASC,
                CASE WHEN amount_band IS NULL THEN 1 ELSE 0 END ASC, COALESCE(amount_band, '') ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )                                              AS cumulative_loss,
        SUM(n) OVER (
            ORDER BY
                loss DESC,
                CASE WHEN product_cd  IS NULL THEN 1 ELSE 0 END ASC, COALESCE(product_cd,  '') ASC,
                CASE WHEN card6       IS NULL THEN 1 ELSE 0 END ASC, COALESCE(card6,       '') ASC,
                CASE WHEN amount_band IS NULL THEN 1 ELSE 0 END ASC, COALESCE(amount_band, '') ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )                                              AS cumulative_n,
        SUM(loss) OVER ()                              AS total_loss,
        SUM(n)    OVER ()                              AS total_n
    FROM grouped
)
SELECT
    COALESCE(product_cd, '缺失')                       AS product_cd,
    COALESCE(card6, '缺失')                            AS card6,
    COALESCE(amount_band, '缺失')                      AS amount_band,
    n,
    loss,
    CASE
        WHEN total_loss = 0.0 THEN 0.0
        ELSE cumulative_loss / total_loss
    END                                                AS cum_loss_share,
    CASE
        WHEN total_n = 0 THEN 0.0
        ELSE CAST(cumulative_n AS DOUBLE) / total_n
    END                                                AS cum_transaction_share
FROM ranked
ORDER BY
    loss DESC,
    CASE WHEN product_cd  IS NULL THEN 1 ELSE 0 END ASC, COALESCE(product_cd,  '') ASC,
    CASE WHEN card6       IS NULL THEN 1 ELSE 0 END ASC, COALESCE(card6,       '') ASC,
    CASE WHEN amount_band IS NULL THEN 1 ELSE 0 END ASC, COALESCE(amount_band, '') ASC;
