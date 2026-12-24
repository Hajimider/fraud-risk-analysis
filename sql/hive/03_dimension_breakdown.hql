-- =============================================================================
-- 03_dimension_breakdown.hql
-- 迁移自: sql/03_dimension_breakdown.sql
-- 功能: 产品线维度 (ProductCD) 交易量、欺诈笔数、欺诈率、欺诈金额与全局占比
-- 调优: ProductCD 仅 5 个枚举值且 W 占 74.45% 属于热点 Key！
--       必须开启 hive.map.aggr = true 并建议打开 hive.groupby.skewindata = true
--       进行 Map 端局部预聚合 + 两阶段随机加盐打散，防止 Reducer 长尾倾斜
-- =============================================================================

SET hive.map.aggr = true;
SET hive.groupby.skewindata = true;

WITH product_totals AS (
    SELECT
        COALESCE(product_cd, '缺失')                    AS product_cd,
        COUNT(1)                                       AS transactions,
        SUM(COALESCE(CAST(is_fraud AS BIGINT), 0))     AS frauds,
        SUM(COALESCE(fraud_amount, 0.0))               AS fraud_amount
    FROM fraud_risk.dwd_fraud_tx_detail_di
    WHERE dt BETWEEN '${start_dt}' AND '${end_dt}'
    GROUP BY COALESCE(product_cd, '缺失')
)
SELECT
    product_cd,
    transactions,
    frauds,
    CASE
        WHEN transactions = 0 THEN 0.0
        ELSE CAST(frauds AS DOUBLE) / transactions
    END                                                AS fraud_rate,
    fraud_amount,
    CASE
        WHEN SUM(fraud_amount) OVER () = 0.0 THEN 0.0
        ELSE fraud_amount / SUM(fraud_amount) OVER ()
    END                                                AS loss_share
FROM product_totals
ORDER BY fraud_amount DESC, product_cd ASC;
