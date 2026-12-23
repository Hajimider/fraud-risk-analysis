-- 30 天时间块和产品线的风险结构
WITH grouped AS (
    SELECT
        block_30d,
        COALESCE(ProductCD, '缺失') AS ProductCD,
        COUNT(*) AS n,
        SUM(isFraud) AS frauds,
        SUM(fraud_amount) AS fraud_amount
    FROM transactions
    GROUP BY block_30d, ProductCD
),
ranked AS (
    SELECT
        *,
        RANK() OVER (PARTITION BY block_30d ORDER BY n DESC) AS mix_rank
    FROM grouped
)
SELECT
    block_30d,
    ProductCD,
    n,
    frauds,
    1.0 * frauds / NULLIF(n, 0) AS fraud_rate,
    fraud_amount,
    mix_rank
FROM ranked
ORDER BY block_30d, mix_rank, ProductCD;
